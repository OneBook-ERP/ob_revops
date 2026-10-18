"""Marketing and sales-ops work: ob_projects Tasks on the projects of teams that
share them with CRM (tasks.projects), optionally linked to the UTM Campaign they
serve. The board is ob_projects' own; CRM adds tasks from its New task dialog.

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

from ob_revops.tasks.constants import MARKETING_TASK_TYPES, TASK_NO_COPY_FIELDS, TASK_TYPES
from ob_revops.tasks.projects import crm_projects, is_crm_project, shared_teams

CAMPAIGN = "UTM Campaign"
FREQUENCIES = ("Daily", "Weekly", "Monthly", "Quarterly")


@frappe.whitelist()
def get_task_options():
	"""What the New task dialog offers; the board itself is ob_projects'."""
	assert_internal()
	return {
		"projects": [{"value": p.name, "label": p.project_name, "team": p.ob_team} for p in crm_projects()],
		"teams": shared_teams(),
		"crm_task_types": TASK_TYPES,
		"campaigns": _campaigns(),
		"owners": [{"value": person["user"], "label": person["full_name"]} for person in team_members()],
		"task_types": frappe.get_all("Task Type", pluck="name", order_by="name asc"),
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
	if not is_crm_project(project):
		frappe.throw(_("Pick an open project of a team that shares its projects with CRM."))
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


def ensure_marketing_setup():
	ensure_task_types()
	ensure_repeatable_tasks()


def ensure_task_types():
	for name in MARKETING_TASK_TYPES:
		if not frappe.db.exists("Task Type", name):
			task_type = frappe.new_doc("Task Type")
			task_type.set("__newname", name)
			task_type.insert(ignore_permissions=True)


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


def _campaigns():
	fields = ["name"] + (["campaign_status"] if frappe.get_meta(CAMPAIGN).has_field("campaign_status") else [])
	rows = frappe.get_all(CAMPAIGN, fields=fields, order_by="creation desc", limit=200)
	return [
		{"value": row.name, "label": row.name, "status": row.get("campaign_status")}
		for row in rows
	]
