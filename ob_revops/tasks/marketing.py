"""Internal marketing and sales-ops work: ob_projects Tasks on Internal projects,
shown as a board inside CRM and linked to the UTM Campaign they serve.

Tasks are created and moved through ob_projects' own endpoints, so its rules
(assignment, the short Internal flow, the cycle log) apply unchanged. A task's
campaign is ob_projects' generic context link: context_doctype "UTM Campaign",
context_record the campaign.
"""

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, today

from ob_projects.api.access import assert_internal
from ob_projects.api.boards import DONE_STATUSES
from ob_projects.api.cards import get_task_cards
from ob_projects.api.meta import team_members
from ob_projects.api.tasks import quick_add_task, update_task

from ob_revops.tasks.constants import INTERNAL_PROJECTS, MARKETING_TASK_TYPES, TASK_NO_COPY_FIELDS

CAMPAIGN = "UTM Campaign"
TODO_STATUSES = ("Created", "Assigned")
# Done work stays on the board this long, so the week's wins are visible.
DONE_DAYS = 14
FREQUENCIES = ("Daily", "Weekly", "Monthly", "Quarterly")
COLUMNS = [("todo", "To do"), ("doing", "In progress"), ("done", "Done")]


@frappe.whitelist()
def get_board(campaign=None, owner=None, status=None, project=None, task_type=None):
	assert_internal()
	projects = internal_projects()
	scope = [["project", "in", [p.name for p in projects] or [""]]]
	if project:
		scope.append(["project", "=", project])
	if campaign:
		scope += [["context_doctype", "=", CAMPAIGN], ["context_record", "=", campaign]]
	if task_type:
		scope.append(["task_type", "=", task_type])
	if owner:
		scope.append(["name", "in", _tasks_of(owner) or [""]])

	open_cards = get_task_cards(
		scope + [["cycle_status", "not in", DONE_STATUSES]], order_by="exp_end_date asc", limit=500
	)
	done_cards = get_task_cards(
		scope + [["cycle_status", "in", DONE_STATUSES], ["modified", ">=", add_days(today(), -DONE_DAYS)]],
		order_by="modified desc",
		limit=200,
	)
	grouped = {
		"todo": [card for card in open_cards if card.cycle_status in TODO_STATUSES],
		"doing": [card for card in open_cards if card.cycle_status not in TODO_STATUSES],
		"done": done_cards,
	}
	return {
		"columns": [
			{"key": key, "label": label, "tasks": grouped[key] if not status or status == key else []}
			for key, label in COLUMNS
		],
		"options": {
			"projects": [{"value": p.name, "label": p.project_name} for p in projects],
			"campaigns": _campaigns(),
			"owners": [{"value": person["user"], "label": person["full_name"]} for person in team_members()],
			"task_types": frappe.get_all("Task Type", pluck="name", order_by="name asc"),
		},
	}


@frappe.whitelist(methods=["POST"])
def create_task(
	subject,
	project,
	campaign=None,
	task_type=None,
	assignee=None,
	exp_end_date=None,
	description=None,
	repeat=None,
):
	"""A marketing task, optionally for a campaign and optionally repeating."""
	if frappe.db.get_value("Project", project, "engagement") != "Internal":
		frappe.throw(_("Marketing tasks go on an internal project."))
	if campaign and not frappe.db.exists(CAMPAIGN, campaign):
		frappe.throw(_("Campaign {0} does not exist.").format(campaign))
	card = quick_add_task(
		subject=subject,
		project=project,
		assignee=assignee or None,
		exp_end_date=exp_end_date or None,
		task_type=task_type or None,
		description=description or None,
	)
	if campaign:
		card = update_task(card.name, {"context_doctype": CAMPAIGN, "context_record": campaign})
	if repeat:
		make_recurring(card.name, repeat)
	return card


@frappe.whitelist()
def campaign_tasks(campaign):
	"""Every task working for one campaign, open first: the campaign's side of the link."""
	assert_internal()
	cards = get_task_cards(
		[["context_doctype", "=", CAMPAIGN], ["context_record", "=", campaign]], order_by="exp_end_date asc"
	)
	return sorted(cards, key=lambda card: card.cycle_status in DONE_STATUSES)


@frappe.whitelist(methods=["POST"])
def make_recurring(task, frequency, end_date=None):
	"""Repeat a task with Frappe's Auto Repeat; each copy goes to the same people."""
	if frequency not in FREQUENCIES:
		frappe.throw(_("Repeat daily, weekly, monthly or quarterly."))
	if not frappe.has_permission("Task", "write", task):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	people = frappe.get_all(
		"ToDo", filters={"reference_type": "Task", "reference_name": task, "status": "Open"}, pluck="allocated_to"
	)
	repeat = frappe.get_doc(
		doctype="Auto Repeat",
		reference_doctype="Task",
		reference_document=task,
		frequency=frequency,
		start_date=today(),
		end_date=end_date or None,
		assignee=[{"user": user} for user in dict.fromkeys(people)],
	).insert(ignore_permissions=True)
	return repeat.name


def task_before_insert(doc, method=None):
	"""A copy made by Auto Repeat starts today, keeps the original's span, and has
	its checklist unticked."""
	if not doc.get("auto_repeat"):
		return
	template = frappe.db.get_value(
		"Task",
		frappe.db.get_value("Auto Repeat", doc.auto_repeat, "reference_document"),
		["exp_start_date", "exp_end_date", "creation"],
		as_dict=True,
	)
	if not template:
		return
	start = getdate(template.exp_start_date or template.creation)
	doc.exp_start_date = today()
	if template.exp_end_date:
		doc.exp_end_date = add_days(today(), max(date_diff(template.exp_end_date, start), 0))
	for row in doc.get("checklist_items") or []:
		row.is_complete = 0


def internal_projects():
	return frappe.get_all(
		"Project",
		filters={"engagement": "Internal", "status": ["!=", "Cancelled"]},
		fields=["name", "project_name"],
		order_by="project_name asc",
	)


def ensure_marketing_setup():
	ensure_task_types()
	ensure_internal_projects()
	ensure_repeatable_tasks()


def ensure_task_types():
	for name in MARKETING_TASK_TYPES:
		if not frappe.db.exists("Task Type", name):
			task_type = frappe.new_doc("Task Type")
			task_type.set("__newname", name)
			task_type.insert(ignore_permissions=True)


def ensure_internal_projects():
	company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
	if not company:
		# ERPNext needs a company on every project; a site without one has nothing to file under.
		return
	for name in INTERNAL_PROJECTS:
		if frappe.db.exists("Project", {"project_name": name}):
			continue
		frappe.get_doc(
			doctype="Project", project_name=name, company=company, engagement="Internal", status="Open"
		).insert(ignore_permissions=True)


def ensure_repeatable_tasks():
	"""Allow Auto Repeat on Task and make ob_projects' bookkeeping start fresh on
	every copy, through property setters owned here (ob_projects is not edited)."""
	frappe.make_property_setter(
		{"doctype": "Task", "doctype_or_field": "DocType", "property": "allow_auto_repeat", "value": 1, "property_type": "Check"},
		validate_fields_for_doctype=False,
	)
	fields = {field.fieldname for field in frappe.get_meta("Task").fields}
	for fieldname in TASK_NO_COPY_FIELDS:
		if fieldname in fields:
			frappe.make_property_setter(
				{"doctype": "Task", "fieldname": fieldname, "property": "no_copy", "value": 1, "property_type": "Check"},
				validate_fields_for_doctype=False,
			)
	frappe.clear_cache(doctype="Task")


def _tasks_of(user):
	"""Tasks a person is on, including finished ones (closing a task closes its ToDos)."""
	return list(
		set(
			frappe.get_all(
				"ToDo",
				filters={"reference_type": "Task", "allocated_to": user, "status": ["!=", "Cancelled"]},
				pluck="reference_name",
			)
		)
	)


def _campaigns():
	fields = ["name"] + (["campaign_status"] if frappe.get_meta(CAMPAIGN).has_field("campaign_status") else [])
	rows = frappe.get_all(CAMPAIGN, fields=fields, order_by="creation desc", limit=200)
	return [
		{"value": row.name, "label": row.name, "status": row.get("campaign_status")}
		for row in rows
	]
