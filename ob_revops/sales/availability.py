"""When a host can be booked: their working hours minus everything already in the way.

Computed live on every request, never stored, so a call or task block put on My Day
hides that time from the booking page at once. A person's day is:

	working hours (their Host Availability, else the site's booking hours)
	- holidays (the Employee's holiday list) and approved leave (HRMS)
	- days already on a submitted timesheet
	- My Day blocks (a booking's block also takes its type's buffer after it)
	- Google Calendar events Frappe synced for them
	- too soon (minimum notice), too far (days ahead), or the daily cap reached

Times inside the system are naive datetimes in the site's time zone; the guest
page talks UTC (`to_utc_iso` / `from_utc_iso`).
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import add_days, cint, get_datetime, get_system_timezone, get_time, getdate, now_datetime, today

from ob_revops.sales.settings import setting

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
CANCELLED = "Cancelled"


def working_hours(user, day):
	"""(start, end) of this person's bookable hours on a day, or None when they're off."""
	day = getdate(day)
	weekday = DAY_NAMES[day.weekday()]
	if frappe.db.exists("Host Availability", user):
		row = frappe.db.get_value(
			"Host Availability Day", {"parent": user, "weekday": weekday}, ["starts", "ends"], as_dict=True
		)
		if not row:
			return None
		starts, ends = row.starts, row.ends
	else:
		if weekday not in _site_days():
			return None
		starts, ends = setting("booking_day_start"), setting("booking_day_end")
	if _on_holiday(user, day) or _on_leave(user, day) or _day_submitted(user, day):
		return None
	return datetime.combine(day, get_time(starts)), datetime.combine(day, get_time(ends))


def busy(user, day):
	"""Every (start, end) already taken on this person's day."""
	from ob_projects.api.blocks import blocks_for

	blocks = blocks_for([user], day, day)
	buffers = _booking_buffers([b.reference_name for b in blocks if b.get("reference_doctype") == "Booking"])
	taken = [
		(
			get_datetime(b.from_time),
			get_datetime(b.to_time) + timedelta(minutes=buffers.get(b.get("reference_name"), 0)),
		)
		for b in blocks
	]
	start = datetime.combine(getdate(day), datetime.min.time())
	events = frappe.get_all(
		"Event",
		filters={
			"owner": user,
			"sync_with_google_calendar": 1,
			"status": ["!=", CANCELLED],
			"starts_on": ["<", start + timedelta(days=1)],
			"ends_on": [">", start],
		},
		fields=["starts_on", "ends_on"],
	)
	return taken + [(get_datetime(e.starts_on), get_datetime(e.ends_on)) for e in events]


def free_slots(meeting_type, user, day):
	"""Start times this host could take a meeting of this type on a day."""
	meeting_type = _doc(meeting_type)
	day = getdate(day)
	if day > getdate(add_days(today(), cint(meeting_type.days_ahead))):
		return []
	hours = working_hours(user, day)
	if not hours or _at_cap(meeting_type, user, day):
		return []
	length = timedelta(minutes=cint(meeting_type.minutes))
	earliest = now_datetime() + timedelta(hours=cint(meeting_type.min_notice_hours))
	taken = busy(user, day)
	slots, start = [], hours[0]
	while start + length <= hours[1]:
		end = start + length
		if start >= earliest and not any(s < end and start < e for s, e in taken):
			slots.append(start)
		start = end
	return slots


def slots_for_type(meeting_type, day):
	"""{start: [hosts free then]} over the type's hosts; empty when it isn't taking bookings."""
	meeting_type = _doc(meeting_type)
	if not meeting_type.is_open():
		return {}
	slots = {}
	for user in meeting_type.active_hosts():
		for start in free_slots(meeting_type, user, day):
			slots.setdefault(start, []).append(user)
	return dict(sorted(slots.items()))


def days_with_slots(meeting_type):
	meeting_type = _doc(meeting_type)
	if not meeting_type.is_open():
		return []
	first = getdate(today())
	return [
		day
		for offset in range(cint(meeting_type.days_ahead) + 1)
		if slots_for_type(meeting_type, day := first + timedelta(days=offset))
	]


def to_utc_iso(value):
	local = get_datetime(value).replace(tzinfo=ZoneInfo(get_system_timezone()))
	return local.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_utc_iso(value):
	moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
	if moment.tzinfo is None:
		moment = moment.replace(tzinfo=UTC)
	return moment.astimezone(ZoneInfo(get_system_timezone())).replace(tzinfo=None)


def _doc(meeting_type):
	return meeting_type if not isinstance(meeting_type, str) else frappe.get_doc("Meeting Type", meeting_type)


def _site_days():
	return {part.strip()[:3].title() for part in (setting("booking_working_days") or "").split(",") if part.strip()}


def _on_holiday(user, day):
	employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, ["holiday_list", "company"], as_dict=True)
	if not employee:
		return False
	holiday_list = employee.holiday_list or frappe.get_cached_value("Company", employee.company, "default_holiday_list")
	return bool(holiday_list) and bool(frappe.db.exists("Holiday", {"parent": holiday_list, "holiday_date": day}))


def _on_leave(user, day):
	if "hrms" not in frappe.get_installed_apps():
		return False
	employee = frappe.db.get_value("Employee", {"user_id": user})
	return bool(employee) and bool(
		frappe.db.exists(
			"Leave Application",
			{"employee": employee, "status": "Approved", "docstatus": 1, "from_date": ["<=", day], "to_date": [">=", day]},
		)
	)


def _day_submitted(user, day):
	# ob_projects turns a day into one timesheet; once submitted it is a record.
	return bool(frappe.db.exists("Timesheet", {"user": user, "start_date": day, "docstatus": 1}))


def _booking_buffers(bookings):
	if not bookings:
		return {}
	rows = frappe.get_all("Booking", filters={"name": ["in", bookings]}, fields=["name", "meeting_type"])
	minutes = {
		row.name: cint(frappe.get_cached_value("Meeting Type", row.meeting_type, "buffer_minutes")) for row in rows
	}
	return minutes


def _at_cap(meeting_type, user, day):
	cap = cint(meeting_type.max_per_host_per_day)
	if not cap:
		return False
	start = datetime.combine(day, datetime.min.time())
	count = frappe.db.count(
		"Booking",
		{
			"host": user,
			"meeting_type": meeting_type.name,
			"status": ["!=", CANCELLED],
			"starts_on": ["between", [start, start + timedelta(days=1, seconds=-1)]],
		},
	)
	return count >= cap
