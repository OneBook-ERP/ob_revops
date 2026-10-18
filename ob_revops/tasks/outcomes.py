"""What closing a CRM task means: an outcome, the lead's stage, and the next step.

The outcome is recorded wherever a task is closed — CRM's own task modal, its
status dropdown, My Day — so the stage move lives in doc_events, not in any one
screen. Screens that can ask (My Day, the CRM form script) also ask for the next
step, so no lead goes dark after its last task.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, get_datetime, now_datetime

from ob_revops.tasks.constants import MEETING_TYPES, OUTCOME_STAGE_MOVES, OUTCOMES, TASK_CLOSED, TASK_TYPES
from ob_revops.tasks.settings import setting


def task_validate(doc, method=None):
	if doc.status == "Done" and not doc.get("outcome"):
		# Closed from somewhere that cannot ask (the status dropdown, a list view).
		doc.outcome = "Done"
	if not doc.is_new() and doc.has_value_changed("due_date"):
		# A new due date is a new promise: alert again if it slips too.
		doc.overdue_alerted_on = None


def task_on_update(doc, method=None):
	if doc.status != "Done":
		return
	if not (doc.has_value_changed("status") or doc.has_value_changed("outcome")):
		return
	move_lead_stage(doc.reference_doctype, doc.reference_docname, doc.outcome)
	if doc.get("task_type") in MEETING_TYPES and doc.outcome in ("Connected", "Done"):
		add_meeting_notes(doc)


def call_log_on_update(doc, method=None):
	"""A logged call with an outcome moves the lead the same way a closed call task does."""
	if doc.get("call_outcome") and doc.has_value_changed("call_outcome"):
		move_lead_stage(doc.reference_doctype, doc.reference_docname, doc.call_outcome)


def move_lead_stage(reference_doctype, reference_name, outcome):
	"""Move a lead forward where the outcome leaves no doubt; otherwise leave it."""
	move = OUTCOME_STAGE_MOVES.get(outcome)
	if reference_doctype != "CRM Lead" or not reference_name or not move:
		return None
	target, from_stages = move
	lead = frappe.get_doc("CRM Lead", reference_name)
	if lead.status not in from_stages or not frappe.db.exists("CRM Lead Status", target):
		return None
	lead.status = target
	lead.save(ignore_permissions=True)
	return target


def add_meeting_notes(task):
	"""Put the meeting notes template on the lead or deal, once per meeting."""
	template = setting("meeting_notes_template")
	if not template or not task.reference_docname:
		return None
	title = _("Notes · {0}").format(task.title)
	existing = frappe.db.exists(
		"FCRM Note",
		{"reference_doctype": task.reference_doctype, "reference_docname": task.reference_docname, "title": title},
	)
	if existing:
		return existing
	note = frappe.get_doc(
		doctype="FCRM Note",
		title=title,
		content=template,
		reference_doctype=task.reference_doctype,
		reference_docname=task.reference_docname,
	).insert(ignore_permissions=True)
	return note.name


@frappe.whitelist(methods=["POST"])
def complete_task(name, outcome, next_title=None, next_type=None, next_due=None):
	"""Close a CRM task with its outcome and, in the same breath, book the next step."""
	task = frappe.get_doc("CRM Task", name)
	_assert_can_close(task)
	if outcome not in OUTCOMES:
		frappe.throw(_("Pick how it went: {0}.").format(", ".join(OUTCOMES)))
	task.status = "Done"
	task.outcome = outcome
	task.save(ignore_permissions=True)

	next_task = None
	if (next_title or "").strip():
		next_task = create_next_step(
			task.reference_doctype, task.reference_docname, next_title, next_type, next_due, task.assigned_to
		)
	return {
		"next_task": next_task,
		"next_step_needed": not next_task and needs_next_step(task.reference_doctype, task.reference_docname),
	}


@frappe.whitelist(methods=["POST"])
def create_next_step(
	reference_doctype, reference_docname, title, task_type=None, due_date=None, assigned_to=None, description=None
):
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Say what the next step is."))
	if task_type and task_type not in TASK_TYPES:
		frappe.throw(_("{0} is not a task type.").format(task_type))
	if reference_docname:
		frappe.get_doc(reference_doctype, reference_docname).check_permission("write")
	task = frappe.get_doc(
		doctype="CRM Task",
		title=title,
		task_type=task_type or None,
		status="Todo",
		due_date=get_datetime(due_date) if due_date else add_to_date(now_datetime(), days=1),
		assigned_to=assigned_to or frappe.session.user,
		reference_doctype=reference_doctype if reference_docname else None,
		reference_docname=reference_docname or None,
		description=description or None,
	).insert(ignore_permissions=True)
	return task.name


@frappe.whitelist()
def needs_next_step(reference_doctype, reference_docname):
	"""An open lead or deal with no open task is about to go dark."""
	if not reference_docname or reference_doctype not in ("CRM Lead", "CRM Deal"):
		return False
	if not _is_open(reference_doctype, reference_docname):
		return False
	return not frappe.db.exists(
		"CRM Task",
		{
			"reference_doctype": reference_doctype,
			"reference_docname": reference_docname,
			"status": ["not in", TASK_CLOSED],
		},
	)


def _is_open(doctype, name):
	values = frappe.db.get_value(doctype, name, ["status", "converted"] if doctype == "CRM Lead" else ["status"], as_dict=True)
	if not values:
		return False
	if values.get("converted"):
		return False
	status_type = frappe.get_cached_value(f"{doctype} Status", values.status, "type")
	return status_type in ("Open", "Ongoing")


def _assert_can_close(task):
	user = frappe.session.user
	if task.assigned_to == user or frappe.has_permission("CRM Task", "write", task):
		return
	frappe.throw(_("That task is assigned to someone else."), frappe.PermissionError)
