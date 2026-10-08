"""Call cadence on leads: count contact attempts, suggest Unresponsive past a limit.

An attempt is an outgoing call log on the lead, a Call task marked Done, or one
logged by hand. Past the limit the lead is only *suggested* for Disqualified
(Unresponsive); a person decides.
"""

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from ob_revops.sales.notify import notify
from ob_revops.sales.settings import setting

OPEN_STAGES = ("New", "Attempting Contact")


@frappe.whitelist(methods=["POST"])
def log_attempt(lead):
	frappe.get_doc("CRM Lead", lead).check_permission("write")
	_count_attempt(lead)
	return frappe.db.get_value("CRM Lead", lead, ["contact_attempts", "status"], as_dict=True)


@frappe.whitelist(methods=["POST"])
def disqualify_unresponsive(lead):
	doc = frappe.get_doc("CRM Lead", lead)
	doc.check_permission("write")
	doc.status = "Disqualified"
	doc.lost_reason = "Unresponsive"
	doc.save()
	return doc.status


def suggests_unresponsive(lead):
	return lead.status in OPEN_STAGES and cint(lead.contact_attempts) >= setting("max_contact_attempts")


def unresponsive_leads(owner=None, limit=50):
	filters = {
		"status": ["in", OPEN_STAGES],
		"contact_attempts": [">=", setting("max_contact_attempts")],
	}
	if owner:
		filters["lead_owner"] = owner
	return frappe.get_list(
		"CRM Lead",
		filters=filters,
		fields=["name", "lead_name", "organization", "lead_owner", "contact_attempts", "last_attempt_on"],
		order_by="last_attempt_on asc",
		limit=limit,
	)


def on_call_log(doc, method=None):
	if doc.type == "Outgoing" and doc.reference_doctype == "CRM Lead" and doc.reference_docname:
		_count_attempt(doc.reference_docname)


def on_task_update(doc, method=None):
	if doc.reference_doctype != "CRM Lead" or doc.get("task_type") != "Call":
		return
	if doc.status == "Done" and doc.has_value_changed("status"):
		_count_attempt(doc.reference_docname)


def _count_attempt(lead):
	"""Written with db_set: an attempt must count even on a lead whose other
	fields would fail today's validation."""
	doc = frappe.get_doc("CRM Lead", lead)
	doc.db_set(
		{"contact_attempts": cint(doc.contact_attempts) + 1, "last_attempt_on": now_datetime()},
		notify=True,
	)
	if doc.status == "New":
		# The first touch is what Attempting Contact means.
		doc.reload()
		doc.status = "Attempting Contact"
		doc.save(ignore_permissions=True)
	if suggests_unresponsive(doc) and cint(doc.contact_attempts) == setting("max_contact_attempts"):
		_notify_owner(doc)


def _notify_owner(lead):
	notify(
		lead.lead_owner,
		_("{0}: {1} attempts without a reply. Disqualify as Unresponsive?").format(
			lead.lead_name or lead.name, lead.contact_attempts
		),
		"CRM Lead",
		lead.name,
	)
