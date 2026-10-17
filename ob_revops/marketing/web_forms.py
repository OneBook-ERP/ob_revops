"""Leads from CRM's own forms (Settings > Forms): event stalls, partner pages.

CRM stamps every form lead with source "Web Form" (rules.SOURCE_ALIASES files a
form without a campaign as Unattributed). The form record carries our campaign
and offer, so a lead from "CODISSIA 2026" lands as Exhibition /
Event in that campaign, owned by the staff member who filled it in at the stall.
A form always creates its lead; a person we already have is flagged on both
records for the Lead Lists merge rather than refused.
"""

import frappe
from frappe import _
from frappe.utils import now_datetime

from ob_revops.marketing import touch as touch_rules

SALES_ROLES = {"Sales User", "Sales Manager", "Marketing User", "Marketing Manager"}


def lead_before_insert(doc, method=None):
	"""CRM Lead before_insert, after CRM's own enrichment has set source "Web Form"."""
	form = submitted_form()
	if not form:
		return
	if form.revops_campaign:
		doc.campaign = form.revops_campaign
	doc.offer = form.revops_offer or doc.offer or frappe.db.get_value("UTM Campaign", doc.campaign, "offer")
	channel = frappe.db.get_value("UTM Campaign", doc.campaign, "channel") if doc.campaign else None
	if channel:
		doc.source = channel
	if not doc.get("lead_owner") and SALES_ROLES & set(frappe.get_roles()):
		doc.lead_owner = frappe.session.user
	if doc.get("marketing_consent"):
		doc.consent_on = now_datetime()
		doc.consent_text = frappe.db.get_single_value("FCRM Settings", "consent_wording")


def lead_after_insert(doc, method=None):
	if not submitted_form():
		return
	if doc.get("capture_notes"):
		frappe.get_doc(
			{
				"doctype": "FCRM Note",
				"title": _("Met at event"),
				"content": frappe.utils.escape_html(doc.capture_notes),
				"reference_doctype": "CRM Lead",
				"reference_docname": doc.name,
			}
		).insert(ignore_permissions=True)
	for other in touch_rules.find_leads(doc.email, doc.mobile_no, exclude=doc.name):
		note = _("Possible duplicate of {0}, from form {1}").format(other, frappe.form_dict.get("web_form"))
		doc.add_comment("Comment", note)
		frappe.get_doc("CRM Lead", other).add_comment("Comment", _("Possible duplicate: {0}").format(doc.name))


def submitted_form():
	"""The Web Form this request is submitting, while CRM's form flow is inserting."""
	name = frappe.form_dict.get("web_form") if frappe.flags.get("in_web_form") else None
	if not name:
		return None
	return frappe.db.get_value("Web Form", name, ["name", "revops_campaign", "revops_offer"], as_dict=True)
