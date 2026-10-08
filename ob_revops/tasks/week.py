"""My Day's week: seven days of one person's blocks and due CRM tasks."""

import frappe
from frappe.utils import add_days, get_datetime, getdate

from ob_projects.api.access import assert_internal
from ob_projects.api.blocks import blocks_for

from ob_revops.api.my_day import record_title
from ob_revops.tasks.capacity import capacity_minutes, minutes
from ob_revops.tasks.constants import TASK_CLOSED


def week_start(day):
	day = getdate(day)
	return add_days(day, -day.weekday())


@frappe.whitelist()
def get_week(date):
	assert_internal()
	user = frappe.session.user
	start = week_start(date)
	end = add_days(start, 6)
	blocks = blocks_for([user], start, end)
	refs = {
		row.name: row
		for row in frappe.get_all(
			"OB Time Entry",
			filters={"name": ["in", [block.name for block in blocks] or [""]]},
			fields=["name", "reference_doctype", "reference_name"],
		)
	}
	tasks = frappe.get_all(
		"CRM Task",
		filters={
			"assigned_to": user,
			"status": ["not in", TASK_CLOSED],
			"due_date": ["between", [f"{start} 00:00:00", f"{end} 23:59:59"]],
		},
		fields=["name", "title", "due_date", "task_type", "reference_doctype", "reference_docname"],
		order_by="due_date asc",
	)
	days = []
	for offset in range(7):
		day = add_days(start, offset)
		mine = [block for block in blocks if getdate(block.entry_date) == day]
		days.append(
			{
				"date": str(day),
				"capacity_minutes": capacity_minutes(day),
				"booked_minutes": sum(minutes(block) for block in mine),
				"blocks": [_block(block, refs.get(block.name)) for block in mine],
				"tasks": [_task(task) for task in tasks if getdate(task.due_date) == day],
			}
		)
	return {"start": str(start), "end": str(end), "days": days}


def _block(block, ref):
	reference_doctype = ref and ref.reference_doctype
	return {
		"name": block.name,
		"title": block.subject or block.title or block.activity_type or "Your own time",
		"from_time": str(block.from_time),
		"to_time": str(block.to_time),
		"kind": "crm" if reference_doctype else ("task" if block.task else "own"),
		"minutes": minutes(block),
	}


def _task(task):
	return {
		"name": task.name,
		"title": task.title,
		"task_type": task.task_type,
		"time": f"{get_datetime(task.due_date):%H:%M}",
		"about": record_title(task.reference_doctype, task.reference_docname) if task.reference_docname else None,
	}
