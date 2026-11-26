"""Guest endpoints behind the public booking page (/book/<slug>) and the visitor's
manage page (/book/manage?t=…).

Everything a guest sees is computed here from the Meeting Type: no CRM data leaves
except first names of the hosts. Slots travel as UTC ISO strings; the page shows
them in the visitor's own time zone. Rate-limited per IP like the old booking page.
"""

import os
from zoneinfo import available_timezones

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, get_datetime, now_datetime

from ob_projects.api.concurrency import retry_on_conflict

from ob_revops.sales import bookings
from ob_revops.sales.availability import days_with_slots, from_utc_iso, slots_for_type, to_utc_iso
from ob_revops.sales.booking import find

PUBLIC_FIELDS = (
	"title",
	"slug",
	"minutes",
	"location",
	"headline",
	"pitch",
	"testimonial",
	"ask_staff_size",
	"ask_current_system",
	"ask_notes",
)


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=240, seconds=60 * 60)
def get_page(slug, k=None):
	meeting = meeting_type(slug)
	is_open = meeting.is_open()
	days = []
	if is_open:
		for day in days_with_slots(meeting):
			days.append({"date": str(day), "slots": [to_utc_iso(start) for start in slots_for_type(meeting, day)]})
	return {
		"type": {
			**{field: meeting.get(field) for field in PUBLIC_FIELDS},
			"bullets": [line.strip() for line in (meeting.bullets or "").splitlines() if line.strip()],
		},
		"hosts": [frappe.utils.get_fullname(row.user).split(" ")[0] for row in meeting.hosts],
		"open": is_open,
		"days": days,
		"for_record": bool(k and _record(k)),
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60)
@retry_on_conflict
def book(slug, start, name, email, mobile=None, company=None, consent=0, time_zone=None, answers=None, touch=None, k=None, website=None):
	if (website or "").strip():
		# The honeypot: a person never fills it. Answer like a success, make nothing.
		return {"booking": frappe.generate_hash(length=32), "start": start, "meet_link": None}
	meeting = meeting_type(slug)
	record = _record(k) if k else None
	booking = bookings.book(
		meeting.name,
		from_utc_iso(start),
		{"name": name, "email": email, "mobile": mobile, "company": company},
		touch=frappe.parse_json(touch) if isinstance(touch, str) else touch,
		consent=cint(consent),
		answers=_answers(meeting, frappe.parse_json(answers) if isinstance(answers, str) else answers),
		reference=(record.doctype, record.name) if record else None,
		time_zone=_time_zone(time_zone),
	)
	return {"booking": booking.manage_token, "start": to_utc_iso(booking.starts_on), "meet_link": booking.meet_link}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=120, seconds=60 * 60)
def get_manage(t):
	booking = _by_token(t)
	# The booking's own type, even if it was renamed or switched off since: the
	# visitor can always see and cancel their meeting.
	meeting = frappe.get_doc("Meeting Type", booking.meeting_type)
	days = []
	if booking.status in bookings_live() and meeting.is_open():
		days = [
			{"date": str(day), "slots": [to_utc_iso(start) for start in slots_for_type(meeting, day)]}
			for day in days_with_slots(meeting)
		]
	page = {"days": days}
	return {
		"status": booking.status,
		"start": to_utc_iso(booking.starts_on),
		"minutes": meeting.minutes,
		"title": meeting.title,
		"slug": meeting.slug,
		"host": frappe.utils.get_fullname(booking.host),
		"meet_link": booking.meet_link,
		"time_zone": booking.visitor_time_zone,
		"days": page["days"],
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60)
@retry_on_conflict
def reschedule(t, start):
	booking = bookings.reschedule(_not_started(_by_token(t)).name, from_utc_iso(start), by="visitor")
	return {"start": to_utc_iso(booking.starts_on)}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60)
@retry_on_conflict
def cancel(t, reason=None):
	bookings.cancel(_not_started(_by_token(t)).name, by="visitor", reason=reason)
	return {"status": "Cancelled"}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=60, seconds=60 * 60)
def invite(t):
	"""The .ics for "Add to calendar" on the confirmation screen."""
	from ob_revops.sales.booking_mail import ics

	return ics(_by_token(t))


def asset_version():
	"""Changes whenever the page's own script or stylesheet does, so a deploy reaches
	visitors whose browsers cached the old files."""
	folder = frappe.get_app_path("ob_revops", "public", "booking")
	stamps = [os.path.getmtime(os.path.join(folder, name)) for name in ("booking.js", "booking.css")]
	return str(int(max(stamps)))


def meeting_type(slug):
	name = frappe.db.get_value("Meeting Type", {"slug": slug, "active": 1})
	if not name:
		raise frappe.DoesNotExistError(_("This booking page doesn't exist."))
	return frappe.get_doc("Meeting Type", name)


def bookings_live():
	return ("Booked", "Rescheduled")


def _by_token(token):
	name = frappe.db.get_value("Booking", {"manage_token": (token or "-")[:64]})
	if not name or len(token or "") < 32:
		raise frappe.DoesNotExistError(_("This link isn't valid any more."))
	return frappe.get_doc("Booking", name)


def _not_started(booking):
	"""Once the meeting has begun, changes go through the host, not the visitor's link."""
	if get_datetime(booking.starts_on) <= now_datetime():
		frappe.throw(_("This meeting has already started. Reply to our email to change it."))
	return booking


def _time_zone(value):
	value = (value or "").strip()[:64]
	return value if value in available_timezones() else None


def _record(key):
	try:
		return find(key)
	except frappe.DoesNotExistError:
		return None


def _answers(meeting, answers):
	answers = answers or {}
	kept = {}
	for field, switch in (("staff_size", "ask_staff_size"), ("current_system", "ask_current_system"), ("notes", "ask_notes")):
		if cint(meeting.get(switch)) and str(answers.get(field) or "").strip():
			kept[field] = str(answers[field]).strip()[:1000]
	return kept
