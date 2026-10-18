"""Fixes to lead and deal fields that the model's rules would have set had the record
been saved after they existed. Each returns only what changes."""

import frappe
from frappe.utils import add_days, cint, today

from ob_revops import defaults
from ob_revops.foundations.cleanup.website_notes import UNATTRIBUTED
from ob_revops.marketing import touch as touch_rules

FIRST_TOUCH_FIELDS = ("first_touch_on", "first_touch_source", "first_touch_medium", "first_touch_campaign", "first_touch_landing_page")
DEAL_ATTRIBUTION = (*touch_rules.TOUCH_FIELDS, *FIRST_TOUCH_FIELDS, "offer", "campaign", "fbc", "fbp")


def lead_fixes(lead, settings):
	fills = {}
	email = touch_rules.normalise_email(lead.email)
	if lead.email and email != lead.email:
		fills["email"] = email
	alias = defaults.SOURCE_ALIASES.get(lead.source)
	if alias:
		fills["source"] = alias[0]
		if not lead.offer:
			fills["offer"] = alias[1]
	if lead.status == "Nurture" and not lead.revisit_on:
		fills["revisit_on"] = add_days(today(), cint(settings.get("nurture_revisit_days")) or 30)
	return fills


def deal_fixes(deal, lead_values, settings):
	"""The deal's attribution from its lead (as cleaned), where the deal has none."""
	fills = {field: lead_values.get(field) for field in DEAL_ATTRIBUTION if not deal.get(field) and lead_values.get(field)}
	if deal.source in UNATTRIBUTED and lead_values.get("source") not in UNATTRIBUTED:
		fills["source"] = lead_values["source"]
	status_type = frappe.get_cached_value("CRM Deal Status", deal.status, "type")
	if status_type == "On Hold" and not deal.follow_up_on:
		fills["follow_up_on"] = add_days(today(), cint(settings.get("stalled_follow_up_days")) or 30)
	return {field: value for field, value in fills.items() if deal.meta.has_field(field)}


def gaps():
	"""What no script should guess: counts for people to work through."""
	return {
		"duplicate leads (see Insights > Data quality to merge)": _duplicate_count(),
		"leads with no email, mobile or phone": count(
			"select count(*) from `tabCRM Lead` where ifnull(email,'')='' and ifnull(mobile_no,'')='' and ifnull(phone,'')=''"
		),
		"leads with an invalid email": count(
			"select count(*) from `tabCRM Lead` where ifnull(email,'')!='' and email not regexp '^[^@ ]+@[^@ ]+[.][^@ ]+$'"
		),
		"leads with no owner": count("select count(*) from `tabCRM Lead` where ifnull(lead_owner,'')=''"),
		"leads owned by a personal email account": count(
			"select count(*) from `tabCRM Lead` where lead_owner regexp '@(gmail|yahoo|outlook|hotmail)[.]'"
		),
		"leads with no lead type": count("select count(*) from `tabCRM Lead` where ifnull(custom_lead_type,'')=''")
		if frappe.get_meta("CRM Lead").has_field("custom_lead_type")
		else 0,
		"leads with no industry": count("select count(*) from `tabCRM Lead` where ifnull(industry,'')=''"),
		"leads still unattributed (as of this run)": count(
			"select count(*) from `tabCRM Lead` where ifnull(source,'') in ('', 'Unattributed', 'Website - Unattributed')"
		),
		"open deals with no value": count(
			"""select count(*) from `tabCRM Deal` d join `tabCRM Deal Status` s on s.name = d.status
			where s.type not in ('Won', 'Lost') and ifnull(d.deal_value, 0) = 0"""
		),
	}


def count(sql):
	return frappe.db.sql(sql)[0][0]


def _duplicate_count():
	leads = frappe.get_all("CRM Lead", fields=["name", "email", "mobile_no"])
	seen, involved = {}, set()
	for lead in leads:
		mobile = touch_rules.normalise_mobile(lead.mobile_no)
		for key in (touch_rules.normalise_email(lead.email), mobile if len(mobile) == 10 else ""):
			if key:
				if key in seen:
					involved.update({seen[key], lead.name})
				seen.setdefault(key, lead.name)
	return len(involved)
