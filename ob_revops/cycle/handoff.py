"""Hand-off: an MQL must be owned and contacted within the SLA.

The clock starts only when a lead *becomes* MQL in this save, so leads that were
MQL before this existed don't all breach at the first hourly check. Contact is a
stage past the Open ones, a first response, a logged call or a sent email.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, get_datetime, now_datetime

from ob_revops.cycle import settings
from ob_revops.cycle.notify import notify_lead_user, sales_managers
from ob_revops.rules import status_type

CONTACTED_STATUS_TYPES = ("Ongoing", "On Hold", "Won")


def lead_validate(doc, method=None):
	start_clock(doc)
	# A breached hand-off still records when it was finally owned and contacted.
	if doc.get("handoff_sla") not in ("Pending", "Breached"):
		return
	if doc.get("lead_owner") and not doc.get("handed_off_on"):
		doc.handed_off_on = now_datetime()
	if not doc.get("handoff_contacted_on") and _contacted_by_stage(doc):
		_close(doc, now_datetime())


@frappe.whitelist()
def get_handoff_queue():
	"""MQLs not yet contacted, due first: pending ones and ones already breached."""
	return frappe.get_list(
		"CRM Lead",
		filters={"handoff_sla": ["in", ("Pending", "Breached")], "handoff_contacted_on": ["is", "not set"]},
		fields=["name", "lead_name", "organization", "lead_owner", "status", "mql_on", "handoff_due_on", "handed_off_on", "handoff_sla", "campaign"],
		order_by="handoff_due_on asc",
		limit_page_length=200,
	)


def start_clock(doc):
	if not doc.get("mql") or doc.get("handoff_due_on"):
		return
	became_mql = doc.is_new() or doc.has_value_changed("mql")
	if not became_mql:
		return
	mql_on = get_datetime(doc.mql_on or now_datetime())
	doc.handoff_due_on = add_to_date(mql_on, hours=settings.get("handoff_sla_hours"))
	doc.handoff_sla = "Pending"


def check_handoff_slas():
	"""Hourly: record contact on open hand-offs, breach the pending ones past due."""
	open_handoffs = frappe.get_all(
		"CRM Lead",
		filters={"handoff_sla": ["in", ("Pending", "Breached")], "handoff_contacted_on": ["is", "not set"]},
		fields=["name", "lead_name", "lead_owner", "mql_on", "handoff_due_on", "handoff_sla"],
	)
	now = now_datetime()
	for lead in open_handoffs:
		contacted_on = _contacted_by_activity(lead)
		if contacted_on:
			in_time = lead.handoff_sla == "Pending" and contacted_on <= get_datetime(lead.handoff_due_on)
			_set(lead.name, contacted_on, "Met" if in_time else "Breached")
		elif lead.handoff_sla == "Pending" and get_datetime(lead.handoff_due_on) < now:
			frappe.db.set_value("CRM Lead", lead.name, "handoff_sla", "Breached", update_modified=False)
			_alert_breach(lead)


def _contacted_by_stage(doc):
	return bool(doc.get("first_responded_on")) or status_type("CRM Lead Status", doc.status) in CONTACTED_STATUS_TYPES


def _contacted_by_activity(lead):
	since = lead.mql_on
	call = frappe.db.sql(
		"""
		select min(coalesce(start_time, creation)) from `tabCRM Call Log`
		where reference_doctype = 'CRM Lead' and reference_docname = %s
			and type = 'Outgoing' and coalesce(start_time, creation) >= %s
		""",
		(lead.name, since),
	)[0][0]
	email = frappe.db.sql(
		"""
		select min(creation) from `tabCommunication`
		where reference_doctype = 'CRM Lead' and reference_name = %s
			and sent_or_received = 'Sent' and creation >= %s
		""",
		(lead.name, since),
	)[0][0]
	times = [get_datetime(t) for t in (call, email) if t]
	return min(times) if times else None


def _close(doc, contacted_on):
	doc.handoff_contacted_on = contacted_on
	if doc.handoff_sla == "Pending":
		doc.handoff_sla = "Met" if contacted_on <= get_datetime(doc.handoff_due_on) else "Breached"


def _set(name, contacted_on, sla):
	frappe.db.set_value(
		"CRM Lead", name, {"handoff_contacted_on": contacted_on, "handoff_sla": sla}, update_modified=False
	)


def _alert_breach(lead):
	label = lead.lead_name or lead.name
	if lead.lead_owner:
		notify_lead_user(lead.lead_owner, lead.name, _("MQL {0} missed its hand-off SLA: contact them now").format(label))
	else:
		label = _("{0} (no owner)").format(label)
	manager = settings.get("handoff_manager")
	for user in [manager] if manager else sales_managers():
		if user != lead.lead_owner:
			notify_lead_user(user, lead.name, _("MQL {0} missed its hand-off SLA").format(label))
