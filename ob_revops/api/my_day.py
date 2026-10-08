"""CRM My Day: a salesperson's day over CRM work and internal tasks.

Blocks are ob_projects' OB Time Entry rows. This module decides what is waiting
for a time and books CRM records onto the timeline; moving, splitting, removing
and submitting the day go straight to ob_projects' own endpoints, so both My Day
pages always agree about the hours.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate

from ob_projects.api.access import assert_internal
from ob_projects.api.blocks import assert_day_open, blocks_for, create_block
from ob_projects.api.boards import DONE_STATUSES
from ob_projects.api.concurrency import retry_on_conflict

CRM_DOCTYPES = ("CRM Lead", "CRM Deal", "CRM Task")
TASK_CLOSED = ("Done", "Canceled")
# How long a card books when dropped, by group. Internal tasks use their size.
MINUTES = {"crm_tasks": 30, "follow_ups": 30, "new_leads": 30, "closing_soon": 60, "internal_tasks": 60}
GROUP_LIMIT = 50


@frappe.whitelist()
def get_day(date):
	assert_internal()
	user = frappe.session.user
	day = getdate(date)
	settings = frappe.get_cached_doc("FCRM Settings")
	window = cint(settings.get("closing_window_days")) or 14

	groups = {
		"crm_tasks": crm_tasks(user),
		"follow_ups": follow_ups(user, day),
		"new_leads": new_leads(user),
		"closing_soon": closing_soon(user, day, window),
		"internal_tasks": internal_tasks(user),
	}
	from_day, before_day = _bookings(user, day)
	carried_over = []
	for key, items in groups.items():
		waiting = []
		for item in items:
			ref = (item["doctype"], item["name"])
			if ref in from_day:
				continue
			# Booked before, never since, still open: it needs a place again.
			(carried_over if ref in before_day else waiting).append(item)
		groups[key] = waiting
	groups["carried_over"] = carried_over

	return {
		"date": str(day),
		"blocks": day_blocks(user, day),
		"groups": groups,
		"settings": {"crm_activity_type": settings.get("crm_activity_type")},
	}


@frappe.whitelist(methods=["POST"])
def schedule(doctype, name, from_time, to_time):
	"""Book a card onto the day. Internal tasks go through ob_projects so its own
	rules (assignment, the task's planned date) still apply."""
	if doctype == "Task":
		return create_block(from_time, to_time, task=name)
	return _book_crm(doctype, name, from_time, to_time)


@retry_on_conflict
def _book_crm(doctype, name, from_time, to_time):
	assert_internal()
	user = frappe.session.user
	if doctype not in CRM_DOCTYPES or not is_mine(doctype, name, user):
		frappe.throw(_("You can only book your own leads, deals and tasks."), frappe.PermissionError)
	if get_datetime(to_time) <= get_datetime(from_time):
		frappe.throw(_("A block has to end after it starts."))
	assert_day_open(user, getdate(from_time))

	block = frappe.get_doc(
		doctype="OB Time Entry",
		user=user,
		from_time=from_time,
		to_time=to_time,
		title=record_title(doctype, name),
		reference_doctype=doctype,
		reference_name=name,
		activity_type=frappe.get_cached_doc("FCRM Settings").get("crm_activity_type") or None,
	)
	block.insert()
	return block.name


@frappe.whitelist(methods=["POST"])
@retry_on_conflict
def complete_crm_task(name):
	assert_internal()
	if not is_mine("CRM Task", name, frappe.session.user):
		frappe.throw(_("That task is assigned to someone else."), frappe.PermissionError)
	task = frappe.get_doc("CRM Task", name)
	task.status = "Done"
	task.save(ignore_permissions=True)


def crm_tasks(user):
	open_mine = {"assigned_to": user, "status": ["not in", TASK_CLOSED]}
	fields = ["name", "title", "due_date", "reference_doctype", "reference_docname"]
	# Soonest due first, in SQL, so the limit never drops the overdue ones;
	# undated tasks fill whatever room is left.
	rows = frappe.get_all(
		"CRM Task",
		filters={**open_mine, "due_date": ["is", "set"]},
		fields=fields,
		order_by="due_date asc",
		limit=GROUP_LIMIT,
	)
	if len(rows) < GROUP_LIMIT:
		rows += frappe.get_all(
			"CRM Task",
			filters={**open_mine, "due_date": ["is", "not set"]},
			fields=fields,
			order_by="creation desc",
			limit=GROUP_LIMIT - len(rows),
		)
	return [
		_item(
			"crm_tasks",
			"CRM Task",
			row.name,
			row.title,
			record_title(row.reference_doctype, row.reference_docname) if row.reference_docname else "No lead or deal",
			row.due_date,
			_route(row.reference_doctype, row.reference_docname) if row.reference_docname else "/crm/tasks/view/list",
		)
		for row in rows
	]


def follow_ups(user, day):
	leads = frappe.get_all(
		"CRM Lead",
		filters={"lead_owner": user, "status": ["in", _statuses("CRM Lead Status", "On Hold")], "revisit_on": ["<=", day]},
		fields=["name", "status", "revisit_on"],
		order_by="revisit_on asc",
		limit=GROUP_LIMIT,
	)
	deals = frappe.get_all(
		"CRM Deal",
		filters={"deal_owner": user, "status": ["in", _statuses("CRM Deal Status", "On Hold")], "follow_up_on": ["<=", day]},
		fields=["name", "status", "follow_up_on"],
		order_by="follow_up_on asc",
		limit=GROUP_LIMIT,
	)
	return [
		_item("follow_ups", "CRM Lead", row.name, record_title("CRM Lead", row.name), f"Revisit · {row.status}", row.revisit_on)
		for row in leads
	] + [
		_item("follow_ups", "CRM Deal", row.name, record_title("CRM Deal", row.name), f"Follow up · {row.status}", row.follow_up_on)
		for row in deals
	]


def new_leads(user):
	rows = frappe.get_all(
		"CRM Lead",
		filters={"lead_owner": user, "converted": 0, "status": ["in", _statuses("CRM Lead Status", "Open")]},
		fields=["name", "status", "source"],
		order_by="creation desc",
		limit=GROUP_LIMIT,
	)
	return [
		_item("new_leads", "CRM Lead", row.name, record_title("CRM Lead", row.name), f"{row.status} · {row.source or 'No source'}", None)
		for row in rows
	]


def closing_soon(user, day, window):
	rows = frappe.get_all(
		"CRM Deal",
		filters={
			"deal_owner": user,
			"status": ["in", _statuses("CRM Deal Status", "Open") + _statuses("CRM Deal Status", "Ongoing")],
			"expected_closure_date": ["<=", add_days(day, window)],
		},
		fields=["name", "status", "expected_closure_date"],
		order_by="expected_closure_date asc",
		limit=GROUP_LIMIT,
	)
	return [
		_item("closing_soon", "CRM Deal", row.name, record_title("CRM Deal", row.name), row.status, row.expected_closure_date)
		for row in rows
	]


def internal_tasks(user):
	assigned = frappe.get_all(
		"ToDo",
		filters={"reference_type": "Task", "allocated_to": user, "status": "Open"},
		pluck="reference_name",
	)
	internal_projects = frappe.get_all("Project", filters={"engagement": "Internal"}, pluck="name")
	if not assigned or not internal_projects:
		return []
	rows = frappe.get_all(
		"Task",
		filters={
			"name": ["in", assigned],
			"project": ["in", internal_projects],
			"cycle_status": ["not in", DONE_STATUSES],
		},
		fields=["name", "subject", "exp_end_date", "project", "task_size"],
		order_by="exp_end_date asc",
		limit=GROUP_LIMIT,
	)
	sizes = dict(frappe.get_all("Task Size", fields=["name", "minutes"], as_list=True))
	projects = dict(
		frappe.get_all("Project", filters={"name": ["in", internal_projects]}, fields=["name", "project_name"], as_list=True)
	)
	return [
		_item(
			"internal_tasks",
			"Task",
			row.name,
			row.subject,
			projects.get(row.project) or row.project,
			row.exp_end_date,
			f"/ob-projects/?task={row.name}",
			minutes=cint(sizes.get(row.task_size)) or MINUTES["internal_tasks"],
		)
		for row in rows
	]


def day_blocks(user, day):
	blocks = blocks_for([user], day, day)
	refs = {
		row.name: row
		for row in frappe.get_all(
			"OB Time Entry",
			filters={"name": ["in", [block.name for block in blocks] or [""]]},
			fields=["name", "reference_doctype", "reference_name"],
		)
	}
	for block in blocks:
		ref = refs.get(block.name) or {}
		block.reference_doctype = ref.get("reference_doctype")
		block.reference_name = ref.get("reference_name")
		if block.reference_name:
			block.route = _route(block.reference_doctype, block.reference_name)
		elif block.task:
			block.route = f"/ob-projects/?task={block.task}"
		else:
			block.route = None
	return blocks


def is_mine(doctype, name, user):
	owner_field = {"CRM Lead": "lead_owner", "CRM Deal": "deal_owner", "CRM Task": "assigned_to"}.get(doctype)
	return bool(owner_field) and frappe.db.get_value(doctype, name, owner_field) == user


def record_title(doctype, name):
	"""A name a person recognises, falling back as far as the record allows."""
	if doctype == "CRM Lead":
		lead = frappe.db.get_value("CRM Lead", name, ["lead_name", "organization"], as_dict=True) or {}
		parts = [part for part in (lead.get("lead_name"), lead.get("organization")) if part]
		return " · ".join(parts) or name
	if doctype == "CRM Deal":
		deal = frappe.db.get_value(
			"CRM Deal", name, ["organization", "organization_name", "lead_name"], as_dict=True
		) or {}
		return deal.get("organization") or deal.get("organization_name") or deal.get("lead_name") or name
	if doctype == "CRM Task":
		return frappe.db.get_value("CRM Task", name, "title") or name
	return name


def _bookings(user, day):
	"""Which records this person has booked from the day on, and which only before it."""
	rows = frappe.get_all(
		"OB Time Entry",
		filters={"user": user},
		or_filters=[["reference_name", "is", "set"], ["task", "is", "set"]],
		fields=["reference_doctype", "reference_name", "task", "entry_date"],
	)
	from_day, before_day = set(), set()
	for row in rows:
		ref = (row.reference_doctype, row.reference_name) if row.reference_name else ("Task", row.task)
		(from_day if getdate(row.entry_date) >= day else before_day).add(ref)
	return from_day, before_day


def _statuses(doctype, status_type):
	return frappe.get_all(doctype, filters={"type": status_type}, pluck="name") or [""]


def _route(doctype, name):
	return {"CRM Lead": f"/crm/leads/{name}", "CRM Deal": f"/crm/deals/{name}"}.get(doctype, "/crm/tasks/view/list")


def _item(group, doctype, name, title, subtitle, due, route=None, minutes=None):
	return {
		"group": group,
		"doctype": doctype,
		"name": name,
		"title": title or name,
		"subtitle": subtitle,
		"due": str(due) if due else None,
		"minutes": minutes or MINUTES[group],
		"route": route or _route(doctype, name),
	}
