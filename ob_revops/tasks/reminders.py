"""Reminders: the morning digest of a person's day and the overdue-task alert."""

import frappe
from frappe import _
from frappe.utils import cint, escape_html, get_datetime, getdate, now_datetime

from ob_projects.api.blocks import blocks_for

from ob_revops.api.my_day import follow_ups, record_title
from ob_revops.tasks.constants import TASK_CLOSED
from ob_revops.tasks.notify import crm_link, notify
from ob_revops.tasks.settings import setting

DIGEST_ROLES = ("Sales User", "Sales Manager")


def send_overdue_alerts():
	"""Each overdue CRM task alerts its assignee once; a new due date rearms it."""
	if not cint(setting("send_overdue_alerts")):
		return
	tasks = frappe.get_all(
		"CRM Task",
		filters={
			"status": ["not in", TASK_CLOSED],
			"due_date": ["<", now_datetime()],
			"assigned_to": ["is", "set"],
			"overdue_alerted_on": ["is", "not set"],
		},
		fields=["name", "title", "due_date", "assigned_to", "reference_doctype", "reference_docname"],
		limit=500,
	)
	for task in tasks:
		about = record_title(task.reference_doctype, task.reference_docname) if task.reference_docname else None
		text = _("Overdue: <b>{0}</b>{1}, due {2}").format(
			escape_html(task.title),
			f" · {escape_html(about)}" if about else "",
			frappe.format(task.due_date, {"fieldtype": "Datetime"}),
		)
		link = crm_link(task.reference_doctype, task.reference_docname)
		notify(
			task.assigned_to,
			text,
			task.reference_doctype,
			task.reference_docname,
			about_doctype="CRM Task",
			about_name=task.name,
			kind="Task",
			email_subject=_("Overdue: {0}").format(task.title),
			email_body=f'<p>{text}</p><p><a href="{link}">{_("Open in CRM")}</a></p>',
		)
		frappe.db.set_value("CRM Task", task.name, "overdue_alerted_on", now_datetime(), update_modified=False)


def send_morning_digest(now=None):
	"""Runs hourly; sends at the configured hour, once a day."""
	now = get_datetime(now or now_datetime())
	if not cint(setting("send_morning_digest")) or now.hour != cint(setting("digest_hour")):
		return
	day = now.date()
	key = f"ob_revops:digest:{day}"
	if frappe.cache.get_value(key):
		return
	frappe.cache.set_value(key, 1, expires_in_sec=26 * 3600)
	for user in digest_recipients():
		digest = digest_for(user, day)
		if not any(digest.values()):
			continue
		notify(
			user,
			"",
			email_subject=_("Your day · {0}").format(frappe.format(day, {"fieldtype": "Date"})),
			email_body=render_digest(digest),
		)


def digest_recipients():
	users = frappe.get_all("Has Role", filters={"role": ["in", DIGEST_ROLES], "parenttype": "User"}, pluck="parent")
	return frappe.get_all(
		"User",
		filters={"name": ["in", list(set(users)) or [""]], "enabled": 1, "user_type": "System User"},
		pluck="name",
	)


def digest_for(user, day):
	day = getdate(day)
	open_tasks = frappe.get_all(
		"CRM Task",
		filters={"assigned_to": user, "status": ["not in", TASK_CLOSED], "due_date": ["<", f"{day} 23:59:59.999999"]},
		fields=["name", "title", "due_date", "reference_doctype", "reference_docname"],
		order_by="due_date asc",
		limit=50,
	)
	start_of_day = get_datetime(f"{day} 00:00:00")
	rows = [_task_row(task) for task in open_tasks]
	return {
		"overdue": [row for row, task in zip(rows, open_tasks) if get_datetime(task.due_date) < start_of_day],
		"due_today": [row for row, task in zip(rows, open_tasks) if get_datetime(task.due_date) >= start_of_day],
		"follow_ups": [{"title": item["title"], "detail": item["subtitle"]} for item in follow_ups(user, day)],
		"booked": [
			{"title": block.subject or block.title or _("Your own time"), "detail": f"{get_datetime(block.from_time):%H:%M}"}
			for block in blocks_for([user], day, day)
		],
	}


def render_digest(digest):
	sections = [
		("overdue", _("Overdue")),
		("due_today", _("Due today")),
		("follow_ups", _("Follow-ups")),
		("booked", _("On your timeline")),
	]
	html = []
	for key, label in sections:
		if not digest[key]:
			continue
		items = "".join(
			f"<li>{escape_html(row['title'])}{' · ' + escape_html(row['detail']) if row.get('detail') else ''}</li>"
			for row in digest[key]
		)
		html.append(f"<h3>{label} ({len(digest[key])})</h3><ul>{items}</ul>")
	html.append(f'<p><a href="{frappe.utils.get_url("/crm/my-day")}">{_("Open My Day")}</a></p>')
	return "".join(html)


def _task_row(task):
	about = record_title(task.reference_doctype, task.reference_docname) if task.reference_docname else ""
	return {"title": task.title, "detail": about}
