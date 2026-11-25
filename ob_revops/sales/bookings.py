"""A booked meeting and everything that follows it.

`book` turns a chosen slot into: the lead (found or created through the same path
as every website form), a Booking, a Demo CRM Task for the host (which puts the
meeting on their calendar, `tasks.calendar`), a My Day block for each person
joining, and the lead or deal moved on. The Booking owns that time: its blocks
can't be dragged or deleted on My Day, because the visitor would never hear of it;
reschedule and cancel go through here.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, now_datetime

from ob_revops.marketing import touch as touch_rules
from ob_revops.marketing.capture import create_inbound_lead
from ob_revops.sales.hosts import choose_host
from ob_revops.sales.stages import advance_to
from ob_revops.sales.system import as_system

BOOKING = "Booking"
TAKEN = "That time was just taken. Pick another one."
LOCKED = "Reschedule from Demos so the visitor is told."
OWNER_FIELD = {"CRM Lead": "lead_owner", "CRM Deal": "deal_owner"}
CLOSED = ("Cancelled", "Held", "No-show")


def book(meeting_type, start, visitor, touch=None, consent=0, answers=None, reference=None, time_zone=None):
	"""Book `start` (site time) for this visitor; returns the Booking."""
	start = get_datetime(start)
	# One booking per type at a time: the slot is re-checked under this lock.
	frappe.db.get_value("Meeting Type", meeting_type, "name", for_update=True)
	meeting = frappe.get_doc("Meeting Type", meeting_type)
	if not meeting.is_open():
		frappe.throw(_("This meeting isn't taking bookings right now."))
	person = _person(visitor)
	touch = touch_rules.clean_touch(touch or {})

	reference = tuple(reference) if reference else _existing_record(person)
	owner = frappe.db.get_value(reference[0], reference[1], OWNER_FIELD[reference[0]]) if reference else None
	host = choose_host(meeting, start, existing_owner=owner)
	if not host:
		frappe.throw(_(TAKEN))

	with as_system():
		if not reference:
			lead = create_inbound_lead(
				person,
				last_touch=touch,
				first_touch=touch,
				offer=meeting.offer or None,
				consent=(cint(consent), frappe.db.get_single_value("FCRM Settings", "consent_wording")),
				message=(answers or {}).get("notes"),
			)
			reference = ("CRM Lead", lead["lead"])
		if not frappe.db.get_value(reference[0], reference[1], OWNER_FIELD[reference[0]]):
			frappe.db.set_value(reference[0], reference[1], OWNER_FIELD[reference[0]], host)

		booking = frappe.get_doc(
			{
				"doctype": BOOKING,
				"meeting_type": meeting.name,
				"starts_on": start,
				"ends_on": add_to_date(start, minutes=cint(meeting.minutes)),
				"host": host,
				"attendees": _attendees(meeting, host),
				"visitor_name": visitor.get("name"),
				"visitor_email": person.get("email"),
				"visitor_mobile": person.get("mobile_no"),
				"visitor_company": person.get("organization"),
				"visitor_time_zone": time_zone,
				"answers": frappe.as_json(answers or {}),
				"consent": cint(consent),
				"touch": frappe.as_json(touch),
				"reference_doctype": reference[0],
				"reference_name": reference[1],
			}
		).insert(ignore_permissions=True)
		booking.db_set("crm_task", _task(booking, meeting))
		place_blocks(booking)
		_move_stage(*reference)
		_tell(booking, "booked")
	return booking


def reschedule(name, start, by="host"):
	"""Move a booking. `by="calendar"` is the host moving it in their own calendar
	(or Google): their choice of time stands; anyone else gets a free slot."""
	booking = frappe.get_doc(BOOKING, name)
	if booking.status in CLOSED:
		frappe.throw(_("This meeting is {0} and can't be moved.").format(_(booking.status).lower()))
	start = get_datetime(start)
	meeting = frappe.get_doc("Meeting Type", booking.meeting_type)
	frappe.db.get_value("Meeting Type", meeting.name, "name", for_update=True)
	# The booking's own blocks are its old time; take them off before asking who's free.
	remove_blocks(booking)
	host = booking.host if by == "calendar" else choose_host(meeting, start, existing_owner=booking.host)
	if not host:
		frappe.throw(_(TAKEN))
	if host != booking.host:
		for row in booking.attendees:
			if row.role == "Host":
				row.user = host
		booking.host = host
	booking.update(
		{
			"starts_on": start,
			"ends_on": add_to_date(start, minutes=cint(meeting.minutes)),
			"status": "Rescheduled",
			"sent_24h": 0,
			"sent_1h": 0,
			"sent_15m": 0,
			"sequence": cint(booking.sequence) + 1,
		}
	)
	booking.save(ignore_permissions=True)
	place_blocks(booking)
	_update_task(booking, due_date=start, assigned_to=host)
	_tell(booking, "rescheduled")
	return booking


def cancel(name, by="host", reason=None):
	booking = frappe.get_doc(BOOKING, name)
	if booking.status == "Cancelled":
		return booking
	booking.update({"status": "Cancelled", "cancel_reason": (reason or "").strip()[:1000] or None, "sequence": cint(booking.sequence) + 1})
	booking.save(ignore_permissions=True)
	remove_blocks(booking)
	_update_task(booking, status="Canceled")
	_tell(booking, "cancelled")
	return booking


def mark_outcome(name, outcome):
	"""Held or No-show, once the meeting has started."""
	if outcome not in ("Held", "No-show"):
		frappe.throw(_("Held or No-show."))
	booking = frappe.get_doc(BOOKING, name)
	if get_datetime(booking.starts_on) > now_datetime():
		frappe.throw(_("Mark how it went after the meeting."))
	booking.db_set("status", outcome)
	if outcome == "Held":
		_update_task(booking, status="Done", outcome="Done")
		_move_stage(booking.reference_doctype, booking.reference_name)
	else:
		# The time was reserved and spent; the task stays open for the follow-up.
		_update_task(booking, outcome="No Answer")
	return booking


def add_person(name, user):
	booking = frappe.get_doc(BOOKING, name)
	if user in [row.user for row in booking.attendees]:
		return booking
	booking.append("attendees", {"user": user, "role": "Added"})
	booking.save(ignore_permissions=True)
	block_for = frappe._dict(booking.as_dict(), attendees=[booking.attendees[-1]])
	place_blocks(block_for)
	# Saving the task refreshes the invite (tasks.calendar).
	_update_task(booking)
	_tell(booking, "added", user)
	return booking


def place_blocks(booking):
	"""A My Day block for each person joining, at the booking's time."""
	names = []
	for row in booking.attendees:
		block = frappe.get_doc(
			{
				"doctype": "OB Time Entry",
				"user": row.user,
				"from_time": booking.starts_on,
				"to_time": booking.ends_on,
				"reference_doctype": BOOKING,
				"reference_name": booking.name,
				"reference_url": _route(booking),
			}
		)
		block.flags.from_booking = True
		block.insert(ignore_permissions=True)
		# Made for a guest by the system; it is the attendee's time, so it is theirs
		# (My Day's own permissions then apply, and the guard explains the refusal).
		block.db_set("owner", row.user, update_modified=False)
		names.append(block.name)
	return names


def remove_blocks(booking):
	for name in frappe.get_all("OB Time Entry", filters={"reference_doctype": BOOKING, "reference_name": booking.name}, pluck="name"):
		block = frappe.get_doc("OB Time Entry", name)
		if block.timesheet:
			# On a submitted timesheet: that time happened, it stays.
			continue
		block.flags.from_booking = True
		block.delete(ignore_permissions=True)


def guard_block(doc, method=None):
	"""OB Time Entry before_save / on_trash: a booking's time moves only with the booking."""
	if doc.get("reference_doctype") != BOOKING or doc.flags.from_booking or doc.is_new():
		return
	if method == "on_trash" or any(doc.has_value_changed(field) for field in ("from_time", "to_time", "user")):
		frappe.throw(_(LOCKED))


def record_title(name):
	row = frappe.db.get_value(BOOKING, name, ["meeting_type", "visitor_company", "visitor_name"], as_dict=True)
	if not row:
		return name
	title = frappe.get_cached_value("Meeting Type", row.meeting_type, "title")
	return f"{title} · {row.visitor_company or row.visitor_name or name}"


def is_attendee(name, user):
	return bool(frappe.db.exists("Booking Attendee", {"parent": name, "parenttype": BOOKING, "user": user}))


def booked_tasks(user):
	"""Demo tasks a live booking already placed on this person's day."""
	return frappe.get_all(
		BOOKING,
		filters={"host": user, "status": ["not in", ("Cancelled",)], "crm_task": ["is", "set"]},
		pluck="crm_task",
	)


def _update_task(booking, **values):
	if not booking.crm_task:
		return
	task = frappe.get_doc("CRM Task", booking.crm_task)
	task.update(values)
	task.flags.booking = booking.name
	task.flags.from_booking = True
	task.save(ignore_permissions=True)


def _tell(booking, kind, *args):
	"""Emails and alerts for a booking event (sales.booking_mail)."""
	from ob_revops.sales import booking_mail

	booking_mail.send_changed(booking, kind, *args)


def _person(visitor):
	name = (visitor.get("name") or "").strip()[:140]
	first, _sep, last = name.partition(" ")
	email = touch_rules.normalise_email(visitor.get("email") or "")
	if not (first and email and frappe.utils.validate_email_address(email)):
		frappe.throw(_("Give your name and a valid email address."))
	person = {"first_name": first, "last_name": last.strip() or None, "email": email}
	if (visitor.get("mobile") or "").strip():
		person["mobile_no"] = visitor["mobile"].strip()[:40]
	if (visitor.get("company") or "").strip():
		person["organization"] = visitor["company"].strip()[:140]
	return {key: value for key, value in person.items() if value}


def _existing_record(person):
	leads = touch_rules.find_leads(person.get("email"), person.get("mobile_no"))
	if not leads:
		return None
	deal = frappe.db.get_value("CRM Deal", {"lead": leads[0]}, "name")
	return ("CRM Deal", deal) if deal else ("CRM Lead", leads[0])


def _attendees(meeting, host):
	rows = [{"user": host, "role": "Host"}]
	rows += [{"user": row.user, "role": "Invited"} for row in meeting.also_invite if row.user != host]
	return rows


def _task(booking, meeting):
	task = frappe.get_doc(
		{
			"doctype": "CRM Task",
			"title": f"{meeting.title} · {booking.visitor_company or booking.visitor_name}",
			"task_type": "Demo",
			"status": "Todo",
			"priority": "High",
			"assigned_to": booking.host,
			"start_date": booking.starts_on.date() if hasattr(booking.starts_on, "date") else get_datetime(booking.starts_on).date(),
			"due_date": booking.starts_on,
			"description": _("Booked online by {0} ({1}).").format(
				frappe.utils.escape_html(booking.visitor_name or ""), frappe.utils.escape_html(booking.visitor_email)
			),
			"reference_doctype": booking.reference_doctype,
			"reference_docname": booking.reference_name,
		}
	)
	task.flags.from_booking = True
	# The calendar finds the booking from this while the task is being made.
	task.flags.booking = booking.name
	return task.insert(ignore_permissions=True).name


def _move_stage(doctype, name):
	"""As the old booking link did: a booked meeting means they're talking to us."""
	if doctype == "CRM Deal":
		advance_to(name, "Demo / Process Audit")
		return
	lead = frappe.get_doc("CRM Lead", name)
	if lead.status in ("New", "Attempting Contact"):
		lead.status = "Connected"
	lead.lead_temperature = "Hot"
	lead.save(ignore_permissions=True)


def _route(booking):
	folder = "deals" if booking.reference_doctype == "CRM Deal" else "leads"
	return f"/crm/{folder}/{booking.reference_name}"
