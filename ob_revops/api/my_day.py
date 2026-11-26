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
# Blocks may also stand for a logged call (tasks.calls), booked for whoever was on it.
BLOCK_DOCTYPES = (*CRM_DOCTYPES, "CRM Call Log", "Booking")
TASK_CLOSED = ("Done", "Canceled")
# How long a card books when dropped, by group. Internal tasks use their size.
MINUTES = {"crm_tasks": 30, "follow_ups": 30, "new_leads": 30, "closing_soon": 60, "internal_tasks": 60}
GROUP_LIMIT = 50
GROUP_LABELS = {
	"carried_over": "Carried over",
	"crm_tasks": "CRM tasks",
	"follow_ups": "Follow-ups",
	"new_leads": "New leads to contact",
	"closing_soon": "Closing soon",
}
LEAD_TITLE_FIELDS = ["name", "lead_name", "organization", "email", "mobile_no"]
DEAL_TITLE_FIELDS = ["name", "organization", "organization_name", "lead_name"]


@frappe.whitelist()
def get_day(date):
	assert_internal()
	user = frappe.session.user
	day = getdate(date)
	settings = frappe.get_cached_doc("FCRM Settings")
	return {
		"date": str(day),
		"blocks": day_blocks(user, day),
		"groups": waiting(user, day, with_project_tasks=True),
		"settings": {"crm_activity_type": settings.get("crm_activity_type")},
	}


def day_cards(user, date, team=None):
	"""ob_projects' My Day hook (`ob_projects_day_sources`): the CRM work waiting
	for a time. Project tasks it lists itself."""
	groups = waiting(user, getdate(date), with_project_tasks=False)
	return [
		{**item, "group": key, "group_label": GROUP_LABELS[key], "url": item["route"]}
		for key, items in groups.items()
		for item in items
	]


def waiting(user, day, with_project_tasks):
	"""Cards waiting for a time, by group, with those booked before and never since
	moved to "carried_over"."""
	window = cint(frappe.get_cached_doc("FCRM Settings").get("closing_window_days")) or 14
	# Cards booked from this day on are left out in SQL, so each group's limit
	# counts only cards still waiting for a time.
	booked = _booked_from(user, day)
	groups = {
		"crm_tasks": crm_tasks(user, booked),
		"follow_ups": follow_ups(user, day, booked),
		"new_leads": new_leads(user, booked),
		"closing_soon": closing_soon(user, day, window, booked),
	}
	if with_project_tasks:
		groups["internal_tasks"] = internal_tasks(user, booked)
	before_day = _booked_before(user, day, [item for items in groups.values() for item in items])
	carried_over = []
	for key, items in groups.items():
		waiting_now = []
		for item in items:
			# Booked before, never since, still open: it needs a place again.
			(carried_over if (item["doctype"], item["name"]) in before_day else waiting_now).append(item)
		groups[key] = waiting_now
	groups["carried_over"] = carried_over
	return groups


@frappe.whitelist(methods=["POST"])
def schedule(doctype, name, from_time, to_time):
	"""Book a card onto the day and return the block as `get_day` shows it. Internal
	tasks go through ob_projects so its own rules (assignment, the task's planned
	date) still apply."""
	if doctype == "Task":
		block_name = create_block(from_time, to_time, task=name)["name"]
	else:
		block_name = _book_crm(doctype, name, from_time, to_time)
	block = frappe.db.get_value("OB Time Entry", block_name, ["user", "entry_date"], as_dict=True)
	return next(row for row in day_blocks(block.user, block.entry_date) if row.name == block_name)


@retry_on_conflict
def _book_crm(doctype, name, from_time, to_time):
	assert_internal()
	user = frappe.session.user
	if get_datetime(to_time) <= get_datetime(from_time):
		frappe.throw(_("A block has to end after it starts."))
	assert_day_open(user, getdate(from_time))
	block = frappe.get_doc(
		doctype="OB Time Entry",
		user=user,
		from_time=from_time,
		to_time=to_time,
		reference_doctype=doctype,
		reference_name=name,
		reference_url=_route(doctype, name),
	)
	block.insert()
	return block.name


def block_before_insert(doc, method=None):
	"""A block booked on a CRM record, from either My Day or a logged call: only the
	record's owner books it, and it gets the record's title and the CRM activity type."""
	if not doc.get("reference_name"):
		return
	if doc.reference_doctype not in BLOCK_DOCTYPES or not is_mine(doc.reference_doctype, doc.reference_name, doc.user):
		frappe.throw(_("You can only book your own leads, deals and tasks."), frappe.PermissionError)
	doc.title = doc.title or record_title(doc.reference_doctype, doc.reference_name)
	# ob_projects fills its own default; CRM time is logged as the CRM activity type.
	doc.activity_type = frappe.get_cached_doc("FCRM Settings").get("crm_activity_type") or doc.activity_type


@frappe.whitelist(methods=["POST"])
@retry_on_conflict
def complete_crm_task(name):
	assert_internal()
	if not is_mine("CRM Task", name, frappe.session.user):
		frappe.throw(_("That task is assigned to someone else."), frappe.PermissionError)
	task = frappe.get_doc("CRM Task", name)
	task.status = "Done"
	task.save(ignore_permissions=True)


def crm_tasks(user, booked=frozenset()):
	from ob_revops.sales.bookings import booked_tasks

	# A booked demo is already on the day as its booking's block.
	booked = {*booked, *(("CRM Task", name) for name in booked_tasks(user))}
	open_mine = _unbooked({"assigned_to": user, "status": ["not in", TASK_CLOSED]}, booked, "CRM Task")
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
	titles = _titles((row.reference_doctype, row.reference_docname) for row in rows if row.reference_docname)
	return [
		_item(
			"crm_tasks",
			"CRM Task",
			row.name,
			row.title,
			titles.get((row.reference_doctype, row.reference_docname)) or row.reference_docname or "No lead or deal",
			row.due_date,
			_route(row.reference_doctype, row.reference_docname) if row.reference_docname else "/crm/tasks/view/list",
		)
		for row in rows
	]


def follow_ups(user, day, booked=frozenset()):
	leads = frappe.get_all(
		"CRM Lead",
		filters=_unbooked(
			{"lead_owner": user, "status": ["in", _statuses("CRM Lead Status", "On Hold")], "revisit_on": ["<=", day]},
			booked,
			"CRM Lead",
		),
		fields=["status", "revisit_on", *LEAD_TITLE_FIELDS],
		order_by="revisit_on asc",
		limit=GROUP_LIMIT,
	)
	deals = frappe.get_all(
		"CRM Deal",
		filters=_unbooked(
			{"deal_owner": user, "status": ["in", _statuses("CRM Deal Status", "On Hold")], "follow_up_on": ["<=", day]},
			booked,
			"CRM Deal",
		),
		fields=["status", "follow_up_on", *DEAL_TITLE_FIELDS],
		order_by="follow_up_on asc",
		limit=GROUP_LIMIT,
	)
	return [
		_item("follow_ups", "CRM Lead", row.name, _lead_title(row), f"Revisit · {row.status}", row.revisit_on)
		for row in leads
	] + [
		_item("follow_ups", "CRM Deal", row.name, _deal_title(row), f"Follow up · {row.status}", row.follow_up_on)
		for row in deals
	]


def new_leads(user, booked=frozenset()):
	rows = frappe.get_all(
		"CRM Lead",
		filters=_unbooked(
			{"lead_owner": user, "converted": 0, "status": ["in", _statuses("CRM Lead Status", "Open")]},
			booked,
			"CRM Lead",
		),
		fields=["status", "source", *LEAD_TITLE_FIELDS],
		order_by="creation desc",
		limit=GROUP_LIMIT,
	)
	return [
		_item("new_leads", "CRM Lead", row.name, _lead_title(row), f"{row.status} · {row.source or 'No source'}", None)
		for row in rows
	]


def closing_soon(user, day, window, booked=frozenset()):
	rows = frappe.get_all(
		"CRM Deal",
		filters=_unbooked(
			{
				"deal_owner": user,
				"status": ["in", _statuses("CRM Deal Status", "Open") + _statuses("CRM Deal Status", "Ongoing")],
				"expected_closure_date": ["<=", add_days(day, window)],
			},
			booked,
			"CRM Deal",
		),
		fields=["status", "expected_closure_date", *DEAL_TITLE_FIELDS],
		order_by="expected_closure_date asc",
		limit=GROUP_LIMIT,
	)
	return [
		_item("closing_soon", "CRM Deal", row.name, _deal_title(row), row.status, row.expected_closure_date)
		for row in rows
	]


def internal_tasks(user, booked=frozenset()):
	assigned = [
		name
		for name in frappe.get_all(
			"ToDo",
			filters={"reference_type": "Task", "allocated_to": user, "status": "Open"},
			pluck="reference_name",
		)
		if ("Task", name) not in booked
	]
	# Every open assigned task, whatever the project: the same list ob_projects' My Day shows.
	if not assigned:
		return []
	rows = frappe.get_all(
		"Task",
		filters={"name": ["in", assigned], "cycle_status": ["not in", DONE_STATUSES]},
		fields=["name", "subject", "exp_end_date", "project", "task_size"],
		order_by="exp_end_date asc",
		limit=GROUP_LIMIT,
	)
	sizes = dict(frappe.get_all("Task Size", fields=["name", "minutes"], as_list=True))
	projects = dict(
		frappe.get_all(
			"Project", filters={"name": ["in", [row.project for row in rows if row.project] or [""]]},
			fields=["name", "project_name"], as_list=True,
		)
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
			fields=["name", "reference_doctype", "reference_name", "reference_url"],
		)
	}
	for block in blocks:
		ref = refs.get(block.name) or {}
		block.reference_doctype = ref.get("reference_doctype")
		block.reference_name = ref.get("reference_name")
		if block.reference_name:
			# A call's block opens the lead or deal it was about, stored when booked.
			block.route = ref.get("reference_url") or _route(block.reference_doctype, block.reference_name)
		elif block.task:
			block.route = f"/ob-projects/?task={block.task}"
		else:
			block.route = None
	return blocks


def is_mine(doctype, name, user):
	if doctype == "Booking":
		from ob_revops.sales.bookings import is_attendee

		return is_attendee(name, user)
	if doctype == "CRM Call Log":
		from ob_revops.tasks.calls import person

		return person(frappe.get_doc(doctype, name)) == user
	owner_field = {"CRM Lead": "lead_owner", "CRM Deal": "deal_owner", "CRM Task": "assigned_to"}.get(doctype)
	return bool(owner_field) and frappe.db.get_value(doctype, name, owner_field) == user


def record_title(doctype, name):
	"""A name a person recognises, falling back as far as the record allows."""
	if doctype == "CRM Task":
		return frappe.db.get_value("CRM Task", name, "title") or name
	if doctype == "Booking":
		from ob_revops.sales.bookings import record_title as booking_title

		return booking_title(name)
	return _titles([(doctype, name)]).get((doctype, name)) or name


def _titles(refs):
	"""Titles for many leads and deals at once: one query per doctype, not per card."""
	names = {}
	for doctype, name in refs:
		names.setdefault(doctype, set()).add(name)
	titles = {}
	for doctype, fields, title in (
		("CRM Lead", LEAD_TITLE_FIELDS, _lead_title),
		("CRM Deal", DEAL_TITLE_FIELDS, _deal_title),
	):
		if names.get(doctype):
			for row in frappe.get_all(doctype, filters={"name": ["in", list(names[doctype])]}, fields=fields):
				titles[(doctype, row.name)] = title(row)
	return titles


def _lead_title(row):
	# Imports leave some leads with neither a name nor a company; a person still
	# recognises an email or a number sooner than an ID.
	parts = [part for part in (row.lead_name, row.organization) if part]
	return " · ".join(parts) or row.email or row.mobile_no or row.name


def _deal_title(row):
	return row.organization or row.organization_name or row.lead_name or row.name


def _booked_from(user, day):
	"""What this person has booked on the day or later."""
	rows = frappe.get_all(
		"OB Time Entry",
		filters={"user": user, "entry_date": [">=", day]},
		or_filters=[["reference_name", "is", "set"], ["task", "is", "set"]],
		fields=["reference_doctype", "reference_name", "task"],
	)
	return {_booked_ref(row) for row in rows}


def _booked_before(user, day, items):
	"""Which of these cards were booked before the day. Only their entries are read."""
	refs = {(item["doctype"], item["name"]) for item in items}
	tasks = [name for doctype, name in refs if doctype == "Task"]
	records = [name for doctype, name in refs if doctype != "Task"]
	or_filters = ([["reference_name", "in", records]] if records else []) + ([["task", "in", tasks]] if tasks else [])
	if not or_filters:
		return set()
	rows = frappe.get_all(
		"OB Time Entry",
		filters={"user": user, "entry_date": ["<", day]},
		or_filters=or_filters,
		fields=["reference_doctype", "reference_name", "task"],
	)
	return {_booked_ref(row) for row in rows} & refs


def _booked_ref(row):
	return (row.reference_doctype, row.reference_name) if row.reference_name else ("Task", row.task)


def _unbooked(filters, booked, doctype):
	names = [name for ref_doctype, name in booked if ref_doctype == doctype]
	return {**filters, "name": ["not in", names]} if names else filters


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
