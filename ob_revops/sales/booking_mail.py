"""What people hear about a booking: the visitor by email (with an invite file), the
team in CRM's bell and by email, and reminders before the meeting.

Visitors see times in their own time zone (picked up by the booking page). Every
link points at the public booking address (`booking_public_base_url`), which is
onebook.app when the website passes /book/* through.
"""

from datetime import timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, get_system_timezone, get_url, now_datetime

from ob_revops.tasks.notify import crm_link, notify

VISITOR_REMINDERS = (("sent_24h", "remind_visitor_24h", timedelta(hours=24)), ("sent_1h", "remind_visitor_1h", timedelta(hours=1)))
HOST_ALERT = ("sent_15m", "remind_host_15m", timedelta(minutes=15))
LIVE = ("Booked", "Rescheduled")
TEMPLATES = "ob_revops/templates/emails"


def send_changed(booking, kind, *args):
	"""booked · rescheduled · cancelled · added (with the added user)."""
	if kind == "added":
		_alert(booking, args[0], _("You were added to {0}").format(_title(booking)))
		return
	_visitor_mail(booking, kind)
	headline = {
		"booked": _("New booking: {0}"),
		"rescheduled": _("Moved: {0}"),
		"cancelled": _("Cancelled: {0}"),
	}[kind].format(_title(booking))
	for row in booking.attendees:
		_alert(booking, row.user, headline)


def send_reschedule_link(booking):
	"""After a no-show: the visitor's own link to pick a new time."""
	_visitor_mail(booking, "reschedule_link")


def send_confirmation(booking):
	_visitor_mail(booking, "booked")


def send_due_reminders(now=None):
	"""Every 5 minutes: each reminder once per booking, a reminder whose moment has
	passed by more than its own window is skipped rather than sent late."""
	now = get_datetime(now or now_datetime())
	rows = frappe.get_all(
		"Booking",
		filters={"status": ["in", LIVE], "starts_on": ["between", [now, now + timedelta(hours=24)]]},
		pluck="name",
	)
	for name in rows:
		booking = frappe.get_doc("Booking", name)
		meeting = frappe.get_cached_doc("Meeting Type", booking.meeting_type)
		start = get_datetime(booking.starts_on)
		due_visitor = [
			(flag, window) for flag, switch, window in VISITOR_REMINDERS if not booking.get(flag) and now >= start - window
		]
		# Only the nearest visitor reminder goes; an earlier one now due is marked done.
		for flag, window in due_visitor:
			if window == min(w for _f, w in due_visitor) and cint(meeting.get(_switch(flag))):
				_visitor_mail(booking, "reminder")
			booking.db_set(flag, 1, update_modified=False)
		flag, switch, window = HOST_ALERT
		if not booking.get(flag) and now >= start - window:
			if cint(meeting.get(switch)):
				for row in booking.attendees:
					_alert(booking, row.user, _("{0} starts in 15 minutes").format(_title(booking)), email=False)
			booking.db_set(flag, 1, update_modified=False)


def ics(booking, method="REQUEST"):
	"""An iCalendar invite. The UID stays the same for one booking, the SEQUENCE grows
	with every change, so calendars update the meeting instead of adding a new one."""
	start, end = (_utc(booking.starts_on), _utc(booking.ends_on))
	host_email = frappe.db.get_value("User", booking.host, "email") or booking.host
	attendees = [booking.visitor_email] + [
		frappe.db.get_value("User", row.user, "email") or row.user for row in booking.attendees
	]
	location = _location(booking)
	lines = [
		"BEGIN:VCALENDAR",
		"VERSION:2.0",
		"PRODID:-//Onebook//Booking//EN",
		f"METHOD:{method}",
		"BEGIN:VEVENT",
		f"UID:booking-{booking.name}@{frappe.local.site}",
		f"SEQUENCE:{cint(booking.sequence)}",
		f"DTSTAMP:{_utc(now_datetime())}",
		f"DTSTART:{start}",
		f"DTEND:{end}",
		f"SUMMARY:{_escape(_title(booking, for_visitor=True))}",
		f"ORGANIZER;CN={_escape(frappe.utils.get_fullname(booking.host))}:mailto:{host_email}",
		*[f"ATTENDEE;RSVP=TRUE:mailto:{email}" for email in attendees if email],
		f"LOCATION:{_escape(location or '')}",
		f"DESCRIPTION:{_escape(_('Reschedule or cancel: {0}').format(manage_url(booking)))}",
		f"STATUS:{'CANCELLED' if method == 'CANCEL' else 'CONFIRMED'}",
		"END:VEVENT",
		"END:VCALENDAR",
	]
	return "\r\n".join(lines) + "\r\n"


def public_url(path):
	base = (frappe.db.get_single_value("FCRM Settings", "booking_public_base_url") or "").strip().rstrip("/")
	return f"{base}{path}" if base else get_url(path)


def manage_url(booking):
	return public_url(f"/book/manage?t={booking.manage_token}")


def _visitor_mail(booking, kind):
	if not booking.visitor_email:
		return
	meeting = frappe.get_cached_doc("Meeting Type", booking.meeting_type)
	context = {
		"booking": booking,
		"meeting": meeting,
		"kind": kind,
		"when": _visitor_time(booking),
		"host_name": frappe.utils.get_fullname(booking.host),
		"location": _location(booking),
		"manage_url": manage_url(booking),
		"book_again_url": public_url(f"/book/{meeting.slug}"),
	}
	subject = {
		"booked": _("Booked: {0} on {1}"),
		"rescheduled": _("Moved: {0} is now on {1}"),
		"cancelled": _("Cancelled: {0} on {1}"),
		"reminder": _("Reminder: {0} on {1}"),
		"reschedule_link": _("Missed you: pick a new time for {0}"),
	}[kind].format(meeting.title, context["when"])
	template = {
		"rescheduled": "booking_changed",
		"cancelled": "booking_changed",
		"reminder": "booking_reminder",
		"reschedule_link": "booking_missed",
	}.get(kind, "booking_confirmed")
	try:
		frappe.sendmail(
			recipients=[booking.visitor_email],
			subject=subject,
			message=frappe.render_template(f"{TEMPLATES}/{template}.html", context),
			reply_to=frappe.db.get_value("User", booking.host, "email"),
			attachments=[{"fname": "invite.ics", "fcontent": ics(booking, method="CANCEL" if kind == "cancelled" else "REQUEST")}],
			reference_doctype="Booking",
			reference_name=booking.name,
		)
	except frappe.OutgoingEmailError:
		frappe.log_error(f"OB RevOps booking: no outgoing email account for {booking.name}")


def _alert(booking, user, headline, email=True):
	link = crm_link(booking.reference_doctype, booking.reference_name)
	text = f"{frappe.utils.escape_html(headline)} · {frappe.format(booking.starts_on, {'fieldtype': 'Datetime'})}"
	notify(
		user,
		text,
		booking.reference_doctype,
		booking.reference_name,
		about_doctype="Booking",
		about_name=booking.name,
		kind="Task",
		email_subject=headline if email else None,
		email_body=f'<p>{text}</p><p><a href="{link}">{_("Open in CRM")}</a></p>',
	)


def _title(booking, for_visitor=False):
	meeting_title = frappe.get_cached_value("Meeting Type", booking.meeting_type, "title")
	if for_visitor:
		return _("{0} with Onebook").format(meeting_title)
	return f"{meeting_title} · {booking.visitor_company or booking.visitor_name or booking.visitor_email}"


def _location(booking):
	meeting = frappe.get_cached_doc("Meeting Type", booking.meeting_type)
	if meeting.location == "Google Meet":
		# Google makes the link when the host's calendar syncs; a fixed room can stand in.
		return booking.meet_link or meeting.location_detail or _("Google Meet (link to follow)")
	if meeting.location == "Phone":
		return _("We'll call you on {0}").format(booking.visitor_mobile) if booking.visitor_mobile else _("Phone call")
	return meeting.location_detail


def _visitor_time(booking):
	zone = booking.visitor_time_zone or get_system_timezone()
	try:
		tz = ZoneInfo(zone)
	except Exception:
		zone, tz = get_system_timezone(), ZoneInfo(get_system_timezone())
	moment = get_datetime(booking.starts_on).replace(tzinfo=ZoneInfo(get_system_timezone())).astimezone(tz)
	return f"{moment.strftime('%a %d %b %Y, %H:%M')} ({zone})"


def _utc(value):
	moment = get_datetime(value).replace(tzinfo=ZoneInfo(get_system_timezone()))
	return moment.astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")


def _escape(text):
	return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _switch(flag):
	return {"sent_24h": "remind_visitor_24h", "sent_1h": "remind_visitor_1h"}[flag]
