"""Team day and week inside CRM: who has what booked, against capacity, plus each
person's CRM task load. Blocks and internal load come from ob_projects' team
schedule, so this view and ob_projects' /team always agree."""

import frappe
from frappe.utils import add_days, getdate, now_datetime

from ob_projects.api.team import get_team_schedule

from ob_revops.tasks.capacity import capacity_minutes, minutes
from ob_revops.tasks.constants import TASK_CLOSED

MAX_DAYS = 7


@frappe.whitelist()
def get_team_view(start, days=1, team=None):
	start = getdate(start)
	days = min(max(int(days or 1), 1), MAX_DAYS)
	end = add_days(start, days - 1)
	schedule = get_team_schedule(str(start), str(end), team=team or None)
	dates = [add_days(start, offset) for offset in range(days)]
	crm_load = _crm_load([person["user"] for person in schedule["people"]])

	people = []
	for person in schedule["people"]:
		load = crm_load.get(person["user"], {})
		people.append(
			{
				"user": person["user"],
				"full_name": person.get("full_name"),
				"image": person.get("image"),
				"open_count": person["open_count"],
				"overdue_count": person["overdue_count"],
				"unscheduled_count": person["unscheduled_count"],
				"crm_open": load.get("open", 0),
				"crm_overdue": load.get("overdue", 0),
				"days": [_day(person["blocks"], day) for day in dates],
			}
		)
	return {"start": str(start), "end": str(end), "dates": [str(day) for day in dates], "workday": schedule["workday"], "people": people}


def _day(blocks, day):
	mine = [block for block in blocks if getdate(block.entry_date) == day]
	return {
		"date": str(day),
		"capacity_minutes": capacity_minutes(day),
		"booked_minutes": sum(minutes(block) for block in mine),
		"blocks": [
			{
				"name": block.name,
				"title": block.subject or block.title or "Own time",
				"from_time": str(block.from_time),
				"to_time": str(block.to_time),
				"project_name": block.project_name,
			}
			for block in mine
		],
	}


def _crm_load(users):
	rows = frappe.get_all(
		"CRM Task",
		filters={"assigned_to": ["in", users or [""]], "status": ["not in", TASK_CLOSED]},
		fields=["assigned_to", "due_date"],
	)
	now = now_datetime()
	load = {}
	for row in rows:
		entry = load.setdefault(row.assigned_to, {"open": 0, "overdue": 0})
		entry["open"] += 1
		if row.due_date and row.due_date < now:
			entry["overdue"] += 1
	return load
