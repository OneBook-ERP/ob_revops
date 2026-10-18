"""Touch data -> the model's channel and campaign, and the identity keys used to
spot a person we already have.

The channel rules are deliberately conservative: a lead is only called paid when
the click says so (a click id or a paid utm_medium). Anything we cannot place is
filed as an unattributed website lead, never guessed into a channel.
"""

import re
from urllib.parse import urlparse

import frappe
from frappe.utils import cstr

TOUCH_FIELDS = (
	"utm_source",
	"utm_medium",
	"utm_campaign",
	"utm_content",
	"utm_term",
	"gclid",
	"fbclid",
	"li_fat_id",
	"landing_page",
	"referrer",
)

SEARCH_ENGINES = ("google", "bing", "duckduckgo", "yahoo", "yandex", "ecosia", "baidu")
PAID_MEDIUMS = ("cpc", "ppc", "cpm", "paid", "paidsocial", "paid_social", "paid-social", "display", "video_ads", "ads", "sponsored")
# utm_source -> (channel when paid, channel when not). None: no organic channel of
# its own, so the website rules decide.
SOCIAL_SOURCES = {
	"facebook": ("Meta Ads", None),
	"fb": ("Meta Ads", None),
	"meta": ("Meta Ads", None),
	"instagram": ("Meta Ads", "Instagram"),
	"ig": ("Meta Ads", "Instagram"),
	"linkedin": ("LinkedIn Ads", "LinkedIn Organic"),
	"lnkd": ("LinkedIn Ads", "LinkedIn Organic"),
	"youtube": ("YouTube Ads", "YouTube"),
	"yt": ("YouTube Ads", "YouTube"),
}
SEARCH_REFERRERS = tuple(f"{engine}." for engine in SEARCH_ENGINES)


def clean_touch(raw):
	"""Only the known touch keys, as trimmed strings, empties dropped."""
	if isinstance(raw, str):
		raw = frappe.parse_json(raw) if raw.strip() else {}
	touch = {}
	for key in (*TOUCH_FIELDS, "at"):
		value = cstr((raw or {}).get(key)).strip()
		if value:
			touch[key] = value[:500]
	return touch


def is_paid(medium):
	medium = (medium or "").lower()
	return medium in PAID_MEDIUMS or medium.startswith("paid") or "cpc" in medium


def channel_for(touch):
	"""The CRM Lead Source this touch belongs to."""
	return _known(_channel(touch or {}))


def _channel(touch):
	if touch.get("gclid"):
		return "Google Ads"
	if touch.get("li_fat_id"):
		return "LinkedIn Ads"
	source = (touch.get("utm_source") or "").lower()
	paid = is_paid(touch.get("utm_medium"))
	if partner_for(touch):
		return "Sales Partner"
	if source:
		if source in SOCIAL_SOURCES:
			# Facebook has no organic channel of its own in the model.
			paid_channel, organic_channel = SOCIAL_SOURCES[source]
			return paid_channel if paid else organic_channel or "Website - Unattributed"
		elif any(source.startswith(engine) for engine in SEARCH_ENGINES):
			return "Google Ads" if paid and source.startswith("google") else "Website - Search"
		elif source == "whatsapp":
			return "WhatsApp"
		elif source == "apollo":
			return "Cold Email (Apollo)"
		else:
			return "Website - Unattributed"
	referrer = touch.get("referrer") or ""
	if not referrer:
		# Direct needs a visit we saw; no touch data at all means we don't know.
		return "Website - Direct" if touch.get("landing_page") else "Website - Unattributed"
	host = (urlparse(referrer).hostname or "").lower()
	if any(part in host for part in SEARCH_REFERRERS):
		return "Website - Search"
	return "Website - Unattributed"


def partner_for(touch):
	"""The Sales Partner whose referral code is the link's utm_source."""
	code = cstr((touch or {}).get("utm_source")).strip()
	return frappe.db.get_value("Sales Partner", {"referral_code": code}) if code else None


def _known(channel):
	return channel if frappe.db.exists("CRM Lead Source", channel) else "Unattributed"


def touch_label(touch):
	"""What first_touch_source records: the utm_source, else where they came from."""
	if touch.get("utm_source"):
		return touch["utm_source"]
	referrer = touch.get("referrer")
	if referrer:
		return urlparse(referrer).hostname or referrer
	return "direct" if touch.get("landing_page") else None


def resolve_campaign(utm_campaign):
	"""A UTM Campaign matched by name or slug, ignoring case."""
	value = cstr(utm_campaign).strip()
	if not value:
		return None
	return frappe.db.get_value("UTM Campaign", {"name": value}) or frappe.db.get_value(
		"UTM Campaign", {"slug": frappe.utils.slug(value)}
	)


def normalise_mobile(number):
	digits = re.sub(r"\D", "", cstr(number))
	return digits[-10:]


def normalise_email(email):
	return cstr(email).strip().lower()


def find_leads(email=None, mobile=None, exclude=None):
	"""Leads that share the normalised email or mobile (mobile_no or phone)."""
	email = normalise_email(email)
	mobile = normalise_mobile(mobile)
	if not email and len(mobile) < 10:
		return []
	conditions, values = [], {"exclude": exclude or ""}
	if email:
		conditions.append("lower(trim(email)) = %(email)s")
		values["email"] = email
	if len(mobile) == 10:
		conditions.append(f"{mobile_sql('mobile_no')} = %(mobile)s or {mobile_sql('phone')} = %(mobile)s")
		values["mobile"] = mobile
	return frappe.db.sql_list(
		f"""select name from `tabCRM Lead`
		where ({' or '.join(conditions)}) and name != %(exclude)s
		order by creation asc""",
		values,
	)


def mobile_sql(column):
	return f"right(regexp_replace(coalesce(`{column}`, ''), '[^0-9]', ''), 10)"
