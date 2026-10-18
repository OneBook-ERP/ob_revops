"""Call cadence on leads: count contact attempts, suggest Unresponsive past a limit.

An attempt is an outgoing call log on the lead, a Call task marked Done, or one
logged by hand. A Call task closed after its call was logged is that same attempt. Past the limit the lead is only *suggested* for Disqualified
(Unresponsive); a person decides.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Coalesce
from frappe.utils import cint, now_datetime

from ob_revops.sales.settings import setting
from ob_revops.tasks.notify import notify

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
	if doc.status != "Done" or not doc.has_value_changed("status"):
		return
	if not _call_logged_since(doc.reference_docname, doc.creation):
		_count_attempt(doc.reference_docname)


def _call_logged_since(lead, since):
	return frappe.db.exists(
		"CRM Call Log",
		{"reference_doctype": "CRM Lead", "reference_docname": lead, "type": "Outgoing", "creation": [">=", since]},
	)


def _count_attempt(lead):
	"""One SQL increment, so two attempts at once both count, and below validation:
	an attempt must count even on a lead whose other fields would fail today."""
	lead_table = frappe.qb.DocType("CRM Lead")
	(
		frappe.qb.update(lead_table)
		.set(lead_table.contact_attempts, Coalesce(lead_table.contact_attempts, 0) + 1)
		.set(lead_table.last_attempt_on, now_datetime())
		.where(lead_table.name == lead)
	).run()
	doc = frappe.get_doc("CRM Lead", lead)
	doc.notify_update()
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
