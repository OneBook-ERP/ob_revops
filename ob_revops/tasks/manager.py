"""The manager queue: what needs a nudge, by rep — overdue tasks, stalled deals,
and open leads or deals with no next step booked."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, now_datetime, today

from ob_revops.api.my_day import record_title
from ob_revops.tasks.constants import TASK_CLOSED
from ob_revops.tasks.settings import setting

MANAGER_ROLES = ("Sales Manager", "System Manager")
LIMIT = 500


@frappe.whitelist()
def get_queue():
	if not set(MANAGER_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("The manager queue is for sales managers."), frappe.PermissionError)
	reps = {}

	def add(user, key, row):
		if not user:
			user = ""
		entry = reps.setdefault(
			user, {"user": user, "overdue_tasks": [], "stalled_deals": [], "no_next_step": []}
		)
		entry[key].append(row)

	for task in overdue_tasks():
		add(task.assigned_to, "overdue_tasks", task)
	for deal in stalled_deals():
		add(deal.deal_owner, "stalled_deals", deal)
	for record in without_next_step():
		add(record.owner_user, "no_next_step", record)

	names = dict(frappe.get_all("User", filters={"name": ["in", list(reps) or [""]]}, fields=["name", "full_name"], as_list=True))
	rows = []
	for user, entry in reps.items():
		entry["full_name"] = names.get(user) or (user or _("Nobody"))
		entry["total"] = len(entry["overdue_tasks"]) + len(entry["stalled_deals"]) + len(entry["no_next_step"])
		rows.append(entry)
	rows.sort(key=lambda row: -row["total"])
	return {
		"reps": rows,
		"totals": {key: sum(len(row[key]) for row in rows) for key in ("overdue_tasks", "stalled_deals", "no_next_step")},
	}


def overdue_tasks():
	rows = frappe.get_all(
		"CRM Task",
		filters={"status": ["not in", TASK_CLOSED], "due_date": ["<", now_datetime()]},
		fields=["name", "title", "due_date", "assigned_to", "task_type", "reference_doctype", "reference_docname"],
		order_by="due_date asc",
		limit=LIMIT,
	)
	for row in rows:
		row.about = record_title(row.reference_doctype, row.reference_docname) if row.reference_docname else None
		row.route = _route(row.reference_doctype, row.reference_docname)
	return rows


def stalled_deals():
	"""Deals parked as Stalled, plus open deals nobody has changed in a while."""
	parked = _statuses("CRM Deal Status", ("On Hold",))
	moving = _statuses("CRM Deal Status", ("Open", "Ongoing"))
	quiet_since = add_days(today(), -(cint(setting("stalled_after_days")) or 14))
	fields = ["name", "status", "deal_owner", "modified", "follow_up_on", "deal_value"]
	rows = frappe.get_all(
		"CRM Deal", filters={"status": ["in", parked]}, fields=fields, order_by="modified asc", limit=LIMIT
	) + frappe.get_all(
		"CRM Deal",
		filters={"status": ["in", moving], "modified": ["<", quiet_since]},
		fields=fields,
		order_by="modified asc",
		limit=LIMIT,
	)
	for row in rows:
		row.title = record_title("CRM Deal", row.name)
		row.route = _route("CRM Deal", row.name)
	return rows


def without_next_step():
	planned = {
		(row.reference_doctype, row.reference_docname)
		for row in frappe.get_all(
			"CRM Task",
			filters={"status": ["not in", TASK_CLOSED], "reference_docname": ["is", "set"]},
			fields=["reference_doctype", "reference_docname"],
		)
	}
	result = []
	for doctype, owner_field, extra in (
		("CRM Lead", "lead_owner", {"converted": 0}),
		("CRM Deal", "deal_owner", {}),
	):
		rows = frappe.get_all(
			doctype,
			filters={"status": ["in", _statuses(f"{doctype} Status", ("Open", "Ongoing"))], **extra},
			fields=["name", "status", owner_field, "modified"],
			order_by="modified asc",
			limit=LIMIT,
		)
		for row in rows:
			if (doctype, row.name) in planned:
				continue
			result.append(
				frappe._dict(
					name=row.name,
					doctype=doctype,
					status=row.status,
					owner_user=row.get(owner_field),
					title=record_title(doctype, row.name),
					route=_route(doctype, row.name),
					modified=row.modified,
				)
			)
	return result


def _statuses(doctype, types):
	return frappe.get_all(doctype, filters={"type": ["in", types]}, pluck="name") or [""]


def _route(doctype, name):
	if not name:
		return "/crm/tasks"
	return {"CRM Lead": f"/crm/leads/{name}", "CRM Deal": f"/crm/deals/{name}"}.get(doctype, "/crm/tasks")
