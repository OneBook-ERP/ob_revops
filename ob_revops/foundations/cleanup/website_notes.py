"""Before `submit_lead`, onebook.app wrote what it knew about a lead into a Comment.
This reads those comments back into the fields they belong in."""

import html
import re
from urllib.parse import parse_qs, urlparse

import frappe
from frappe.utils import cstr, strip_html

from ob_revops import defaults
from ob_revops.marketing import touch as touch_rules

TOOLS = {"tally": "Tally", "zoho": "Zoho", "sap": "SAP", "odoo": "Odoo", "spreadsheets": "Excel / Spreadsheets", "other": "Other"}
PAGE_PARAMS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "gclid", "fbclid", "li_fat_id")


def comment_text(content):
	content = re.sub(r"<br\s*/?>|</p>", "\n", cstr(content))
	return html.unescape(strip_html(content))


def parse(text):
	"""The fields one site comment tells us, as {fieldname: value}."""
	found = {}
	found.update(_header(text))
	found.update(_page(text))
	found.update(_traffic(text))
	found.update(_wizard(text))
	return {field: value for field, value in found.items() if value}


def _header(text):
	match = re.search(r"Form:\s*(?P<form>[^.\n]+)\.\s*Currently using:\s*(?P<tool>[^(\n]+?)\s*\(CTA:\s*(?P<cta>[^)]+)\)", text)
	if not match:
		return {}
	form = match.group("form").strip()
	return {
		"offer": defaults.WEBSITE_FORM_OFFER_MAP.get(form.lower()),
		"custom_form_type": "Landing Page",
		"custom_current_system": TOOLS.get(match.group("tool").strip().lower(), match.group("tool").strip()),
		"custom_cta": match.group("cta").strip(),
	}


def _page(text):
	match = re.search(r"Page:\s*(\S+)", text)
	if not match:
		return {}
	url = urlparse(match.group(1))
	params = {key: values[0] for key, values in parse_qs(url.query).items()}
	found = {key: params.get(key) for key in PAGE_PARAMS}
	found["landing_page"] = f"{url.scheme}://{url.netloc}{url.path}"
	found["gad_campaignid"] = params.get("gad_campaignid")
	return found


def _traffic(text):
	"""`Traffic: paid_google | source=host | medium= | campaign= | landing=/x | gclid=…`.
	Its source is the referring site when it is a host name, else a utm_source."""
	match = re.search(r"Traffic:\s*[^|\n]+\|(?P<rest>[^\n]*)", text)
	if not match:
		return {}
	pairs = {}
	for part in match.group("rest").split("|"):
		key, _, value = part.partition("=")
		pairs[key.strip()] = value.strip()
	source = pairs.get("source", "")
	return {
		"traffic_seen": True,
		"referrer": f"https://{source}/" if "." in source else None,
		"utm_source": source if source and "." not in source else None,
		"utm_medium": pairs.get("medium"),
		"utm_campaign": pairs.get("campaign"),
		"gclid": pairs.get("gclid"),
	}


def _wizard(text):
	if "Wizard results" not in text:
		return {}
	answers = dict(re.findall(r"^(Industry|Team size|Current tool):\s*(.+)$", text, re.M))
	industry = cstr(answers.get("Industry")).strip()
	team = cstr(answers.get("Team size")).strip()
	return {
		"offer": "Self Diagnose",
		"custom_form_type": "Self Diagnose",
		"industry": defaults.WEBSITE_INDUSTRY_MAP.get(industry),
		"custom_company_size_meta": team,
		"no_of_employees": defaults.WEBSITE_TEAM_SIZE_MAP.get(team),
		"custom_current_system": cstr(answers.get("Current tool")).strip(),
	}


def lead_fills(lead, comments):
	"""What the lead's site comments add: only fields still empty, and a channel only
	where the lead is filed as unattributed."""
	found = {}
	for content in comments:
		for field, value in parse(comment_text(content)).items():
			found.setdefault(field, value)
	if not found:
		return {}
	campaign = _campaign_for(found.pop("gad_campaignid", None))
	if campaign:
		found["campaign"] = campaign
	# Only the Traffic line says there was no referrer; without it, an empty
	# referrer means the site didn't record one, not a direct visit.
	traffic_seen = found.pop("traffic_seen", False)
	fills = {field: value for field, value in found.items() if _is_unanswered(lead, field) and value != lead.get(field)}
	touch = {**{key: lead.get(key) for key in touch_rules.TOUCH_FIELDS}, **fills}
	channel = touch_rules.channel_for(touch)
	if lead.source in UNATTRIBUTED and channel not in UNATTRIBUTED and (channel != "Website - Direct" or traffic_seen):
		fills["source"] = channel
	if not lead.get("first_touch_landing_page") and touch.get("landing_page"):
		fills.update(_first_touch(lead, touch, traffic_seen))
	offer = fills.get("offer") or lead.get("offer")
	if offer and not lead.get("lead_temperature"):
		fills["lead_temperature"] = frappe.get_cached_value("Lead Offer", offer, "intent")
	return {field: value for field, value in fills.items() if value}


UNATTRIBUTED = (None, "", "Unattributed", "Website - Unattributed")


def _first_touch(lead, touch, traffic_seen):
	"""The site's only record of the visit is also the first one we know of."""
	label = touch_rules.touch_label(touch)
	return {
		"first_touch_on": lead.get("first_touch_on") or lead.creation,
		"first_touch_source": lead.get("first_touch_source") or (label if label != "direct" or traffic_seen else None),
		"first_touch_medium": lead.get("first_touch_medium") or touch.get("utm_medium"),
		"first_touch_campaign": lead.get("first_touch_campaign") or touch.get("utm_campaign"),
		"first_touch_landing_page": touch["landing_page"],
	}


def _is_unanswered(lead, field):
	if not lead.meta.has_field(field):
		return False
	if field == "no_of_employees":
		# CRM's form default, on almost every lead; not an answer.
		return lead.get(field) in (None, "", "1-10")
	return not lead.get(field)


def _campaign_for(google_campaign_id):
	"""Google's campaign id, matched through the spend rows that name our campaign."""
	if not google_campaign_id:
		return None
	return frappe.db.get_value(
		"Ad Spend Daily",
		{"platform": "Google Ads", "platform_campaign_id": google_campaign_id, "campaign": ["is", "set"]},
		"campaign",
	)
