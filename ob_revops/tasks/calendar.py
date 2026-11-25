"""Meetings and demos on the calendar, two ways.

A CRM task of type Meeting or Demo with a due time and an assignee keeps one
Frappe Event (reference: the task) on the assignee's calendar. When that person
has connected Google Calendar (Frappe's own integration, per user), the Event is
marked for sync and Frappe pushes it to Google; changes pulled back from Google
save the Event, and the Event's time flows back onto the task. Nothing here talks
to Google directly.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime

from ob_revops.tasks.constants import MEETING_TYPES
from ob_revops.tasks.notify import crm_link
from ob_revops.tasks.settings import setting

EVENT_STATUS = {"Done": "Completed", "Canceled": "Cancelled"}


def task_on_update(doc, method=None):
	if doc.flags.from_calendar:
		return
	event_name = _event_of(doc.name)
	if not (doc.get("task_type") in MEETING_TYPES and doc.due_date and doc.assigned_to):
		if event_name:
			# No longer a meeting (or no longer has a time): take it off the calendar.
			_set_event(frappe.get_doc("Event", event_name), status="Cancelled")
		return
	event = frappe.get_doc("Event", event_name) if event_name else _new_event(doc)
	starts_on = get_datetime(doc.due_date)
	# Google can refuse (expired token, quota). The task is the record that matters,
	# so a calendar failure is logged and undone, never allowed to block the save.
	values = {
		"subject": doc.title,
		"starts_on": starts_on,
		"ends_on": add_to_date(starts_on, minutes=cint(setting("meeting_minutes")) or 30),
		"status": EVENT_STATUS.get(doc.status, "Open"),
		"description": _description(doc),
	}
	booking = _booking_for(doc)
	if booking:
		# A booked meeting: its own length, location, Meet link and the team invited.
		values.update(booking_event_values(booking, synced=cint(event.sync_with_google_calendar)))
		_set_participants(event, booking)
	frappe.db.savepoint("ob_revops_calendar")
	try:
		_set_event(event, **values)
	except Exception:
		frappe.db.rollback(save_point="ob_revops_calendar")
		frappe.log_error(f"OB RevOps: calendar sync failed for CRM Task {doc.name}")
		frappe.clear_last_message()


def task_on_trash(doc, method=None):
	event_name = _event_of(doc.name)
	if event_name:
		frappe.delete_doc("Event", event_name, ignore_permissions=True)


def event_on_update(doc, method=None):
	"""A meeting moved on the calendar (or in Google) moves its task."""
	if doc.reference_doctype != "CRM Task" or not doc.reference_docname:
		return
	_keep_meet_link(doc)
	if doc.flags.from_crm_task:
		return
	booking = frappe.db.get_value("Booking", {"crm_task": doc.reference_docname, "status": ["in", ("Booked", "Rescheduled")]})
	if booking:
		# A booked meeting moved in the calendar: move the booking, so the visitor hears.
		from ob_revops.sales.bookings import reschedule

		if get_datetime(frappe.db.get_value("Booking", booking, "starts_on")) != get_datetime(doc.starts_on):
			reschedule(booking, doc.starts_on, by="calendar")
		return
	due = frappe.db.get_value("CRM Task", doc.reference_docname, "due_date")
	if due is not None and get_datetime(due) != get_datetime(doc.starts_on):
		frappe.db.set_value("CRM Task", doc.reference_docname, "due_date", get_datetime(doc.starts_on))


def _new_event(task):
	event = frappe.new_doc("Event")
	event.update(
		{
			"owner": task.assigned_to,
			"event_type": "Private",
			"event_category": "Meeting",
			"reference_doctype": "CRM Task",
			"reference_docname": str(task.name),
		}
	)
	calendar = frappe.db.get_value(
		"Google Calendar",
		{"user": task.assigned_to, "enable": 1, "push_to_google_calendar": 1},
		["name", "google_calendar_id"],
		as_dict=True,
	)
	if calendar:
		event.update(
			{
				"sync_with_google_calendar": 1,
				"google_calendar": calendar.name,
				"google_calendar_id": calendar.google_calendar_id,
			}
		)
	return event


def booking_event_values(booking, synced):
	"""What a booking adds to its task's event. Google makes the Meet link, so it is
	asked for only on a calendar that syncs to Google."""
	meeting = frappe.get_cached_doc("Meeting Type", booking.meeting_type)
	meet = meeting.location == "Google Meet"
	location = {
		"Google Meet": booking.meet_link,
		"Phone": booking.visitor_mobile,
		"Office": meeting.location_detail,
		"Fixed link": meeting.location_detail,
	}.get(meeting.location)
	return {
		"ends_on": get_datetime(booking.ends_on),
		"add_video_conferencing": 1 if meet and synced else 0,
		"location": location or None,
	}


def _booking_for(task):
	"""The booking behind a Demo task: named on the task while it is being made, then
	found by its link."""
	name = task.flags.get("booking") or frappe.db.get_value("Booking", {"crm_task": task.name})
	return frappe.get_doc("Booking", name) if name else None


def _set_participants(event, booking):
	"""The team on the invite. The visitor is left off: they get our own email with
	the invite file, and Google would send them a second one."""
	emails = [frappe.db.get_value("User", row.user, "email") or row.user for row in booking.attendees]
	if sorted(p.email for p in event.event_participants) == sorted(emails):
		return
	event.set("event_participants", [{"reference_doctype": "User", "reference_docname": row.user, "email": email} for row, email in zip(booking.attendees, emails, strict=True)])
	event.flags.participants_changed = True


def _keep_meet_link(event):
	if not event.get("google_meet_link"):
		return
	booking = frappe.db.get_value("Booking", {"crm_task": event.reference_docname}, ["name", "meet_link"], as_dict=True)
	if booking and booking.meet_link != event.google_meet_link:
		frappe.db.set_value("Booking", booking.name, "meet_link", event.google_meet_link, update_modified=False)


def _set_event(event, **values):
	if (
		not event.is_new()
		and not event.flags.participants_changed
		and all(_same(event.get(key), value) for key, value in values.items())
	):
		return
	event.update(values)
	event.flags.from_crm_task = True
	if not event.is_new():
		event.save(ignore_permissions=True)
		return
	owner = event.owner
	event.insert(ignore_permissions=True)
	# insert() stamps the session user as owner; a Private event shows only to its owner.
	if owner and owner != event.owner:
		event.db_set("owner", owner, update_modified=False)


def _same(current, value):
	if hasattr(value, "year"):
		return current is not None and get_datetime(current) == get_datetime(value)
	return (current or "") == (value or "")


def _event_of(task_name):
	return frappe.db.get_value("Event", {"reference_doctype": "CRM Task", "reference_docname": str(task_name)})


def _description(task):
	link = crm_link(task.reference_doctype, task.reference_docname)
	return f'<p>{_("CRM task")}: <a href="{link}">{frappe.utils.escape_html(task.title)}</a></p>'
