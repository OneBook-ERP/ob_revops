"""Logged calls on My Day: the time a call took, and a call back when it went unanswered.

A CRM Call Log, logged by hand or by telephony, becomes a block on the day of the
person who made or took it, so call time reaches the timesheet without anyone
booking it. A call nobody answered also books a "Call back" CRM Task for the next
working day, unless the lead or deal already has an open task.

The call is the record: logging it never fails because of this module. A day
already on a submitted timesheet, or a person without an Employee, simply gets no
block.
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, get_datetime, getdate

from ob_projects.api.access import is_internal

from ob_revops.tasks.outcomes import needs_next_step

CALL_LOG = "CRM Call Log"
# Telephony creates the log while it rings; the time is known once it ends.
ENDED = ("Completed", "Busy", "No Answer", "Failed")
MISSED = ("Busy", "No Answer", "Failed")
MISSED_OUTCOMES = ("No Answer", "Call Back")
# A call that never connected still took dialling and a voicemail.
MIN_MINUTES = 5
RECORDS = ("CRM Lead", "CRM Deal")


def call_log_on_update(doc, method=None):
	if doc.status not in ENDED:
		return
	_safely(book_call, doc)
	if doc.status in MISSED or doc.get("call_outcome") in MISSED_OUTCOMES:
		_safely(book_call_back, doc)


def book_call(log):
	user = person(log)
	if not user or not is_internal(user):
		return None
	if frappe.db.exists("OB Time Entry", {"reference_doctype": CALL_LOG, "reference_name": log.name}):
		return None
	start, end = call_times(log)
	if not day_is_open(user, start):
		return None
	block = frappe.get_doc(
		doctype="OB Time Entry",
		user=user,
		from_time=start,
		to_time=end,
		reference_doctype=CALL_LOG,
		reference_name=log.name,
		reference_url=route(log),
		title=title(log),
	).insert(ignore_permissions=True)
	return block.name


def book_call_back(log):
	if log.reference_doctype not in RECORDS or not log.reference_docname:
		return None
	if not needs_next_step(log.reference_doctype, log.reference_docname):
		return None
	user = person(log)
	task = frappe.get_doc(
		doctype="CRM Task",
		title=_("Call back"),
		task_type="Call",
		status="Todo",
		due_date=next_working_day(call_times(log)[0]),
		assigned_to=user or None,
		reference_doctype=log.reference_doctype,
		reference_docname=log.reference_docname,
	).insert(ignore_permissions=True)
	return task.name


def person(log):
	"""Whoever was on our end of the line."""
	user = log.get("caller") if log.type == "Outgoing" else log.get("receiver")
	if not user and log.owner not in ("Guest", "Administrator"):
		user = log.owner
	return user


def call_times(log):
	start = get_datetime(log.start_time or log.creation)
	end = get_datetime(log.end_time) if log.end_time else add_to_date(start, seconds=cint(log.duration))
	return start, max(end, add_to_date(start, minutes=MIN_MINUTES))


def title(log):
	from ob_revops.api.my_day import record_title

	if log.reference_doctype in RECORDS and log.reference_docname:
		who = record_title(log.reference_doctype, log.reference_docname)
	else:
		who = log.get("to") if log.type == "Outgoing" else log.get("from")
	return _("Call · {0}").format(who or _("unknown number"))


def route(log):
	if log.reference_doctype in RECORDS and log.reference_docname:
		folder = "leads" if log.reference_doctype == "CRM Lead" else "deals"
		return f"/crm/{folder}/{log.reference_docname}"
	return "/crm/call-logs"


def day_is_open(user, when):
	return not frappe.db.exists("Timesheet", {"user": user, "start_date": getdate(when), "docstatus": 1})


def working_days():
	"""Days worked per week from Monday, as ob_projects plans capacity."""
	return cint(frappe.get_cached_doc("OB Projects Settings").get("working_days_per_week")) or 6


def next_working_day(when):
	day = add_days(get_datetime(when), 1)
	while day.weekday() >= working_days():
		day = add_days(day, 1)
	return day


def _safely(action, log):
	frappe.db.savepoint("ob_call_on_my_day")
	try:
		action(log)
	except Exception:
		frappe.db.rollback(save_point="ob_call_on_my_day")
		frappe.log_error(title=f"My Day: {action.__name__} for call {log.name}")
