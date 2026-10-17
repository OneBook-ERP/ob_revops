"""The public demo booking page's backend.

Each lead or deal gets an unguessable `booking_key`; the link carries it. Free
times come from the owner's working hours in Settings minus their My Day blocks
(OB Time Entry, ob_projects' `blocks_for`). Booking makes a Demo CRM Task for the
owner, a block on their My Day so the time is taken, and moves the record on.
Guest endpoints are rate-limited per IP.
"""

from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, get_datetime, get_time, get_url, getdate, now_datetime, today

from ob_revops.sales.settings import setting
from ob_revops.sales.stages import advance_to
from ob_revops.sales.system import as_system
from ob_revops.tasks.notify import notify

BOOKABLE = ("CRM Deal", "CRM Lead")
OWNER_FIELD = {"CRM Deal": "deal_owner", "CRM Lead": "lead_owner"}
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


@frappe.whitelist()
def get_booking_link(doctype, name):
	if doctype not in BOOKABLE:
		frappe.throw(_("Only leads and deals have a booking link."))
	frappe.get_doc(doctype, name).check_permission("read")
	return f"{get_url()}/book-demo?k={booking_key(doctype, name)}"


def booking_key(doctype, name):
	key = frappe.db.get_value(doctype, name, "booking_key")
	if not key:
		key = frappe.generate_hash(length=24)
		frappe.db.set_value(doctype, name, "booking_key", key, update_modified=False)
	return key


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=120, seconds=60 * 60)
def get_page(k):
	"""What the booking page shows: who, and the days with free times."""
	record = find(k)
	return {
		"with": frappe.db.get_value("User", record.owner, "full_name") or _("OneBook"),
		"organization": record.organization,
		"minutes": setting("booking_slot_minutes"),
		"days": [
			{"date": str(day), "slots": slots}
			for day in _days()
			if (slots := _free_slots(record.owner, day))
		],
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=60 * 60)
def book(k, start, name, email, notes=None):
	record = find(k)
	start = get_datetime(start)
	if start.strftime("%H:%M") not in _free_slots(record.owner, getdate(start)):
		frappe.throw(_("That time was just taken. Pick another one."))
	name, email = (name or "").strip()[:140], (email or "").strip()[:140]
	if not (name and frappe.utils.validate_email_address(email)):
		frappe.throw(_("Give your name and a valid email address."))
	with as_system():
		task = _task(record, start, name, email, notes)
		_block(record, start)
		_move(record)
	notify(record.owner, _("{0} booked a demo for {1}").format(name, start.strftime("%d %b %H:%M")), record.doctype, record.name)
	return {"task": task, "start": str(start)}


def slot_starts(key, day):
	return _free_slots(find(key).owner, getdate(day))


def find(key):
	for doctype in BOOKABLE:
		row = frappe.db.get_value(
			doctype,
			{"booking_key": key or "-"},
			["name", OWNER_FIELD[doctype], "organization"],
			as_dict=True,
		)
		if row:
			return frappe._dict(doctype=doctype, name=row.name, owner=row[OWNER_FIELD[doctype]], organization=row.organization)
	raise frappe.DoesNotExistError(_("This booking link is not valid any more."))


def _days():
	return [getdate(add_days(today(), offset)) for offset in range(setting("booking_days_ahead") + 1)]


def _free_slots(owner, day):
	if not owner or day not in _days() or DAY_NAMES[day.weekday()] not in _working_days():
		return []
	from ob_projects.api.blocks import blocks_for

	busy = [(get_datetime(b.from_time), get_datetime(b.to_time)) for b in blocks_for([owner], day, day)]
	length = timedelta(minutes=setting("booking_slot_minutes"))
	earliest = now_datetime() + timedelta(hours=cint(setting("booking_min_notice_hours")))
	start = datetime.combine(day, get_time(setting("booking_day_start")))
	end = datetime.combine(day, get_time(setting("booking_day_end")))
	slots = []
	while start + length <= end:
		if start >= earliest and not any(s < start + length and start < e for s, e in busy):
			slots.append(start.strftime("%H:%M"))
		start += length
	return slots


def _working_days():
	return {day.strip()[:3].title() for day in setting("booking_working_days").split(",")}


def _task(record, start, name, email, notes):
	values = dict(
		doctype="CRM Task",
		title=_("Demo: {0}").format(record.organization or name),
		description=_("Booked online by {0} ({1}).").format(name, email) + (f"<p>{frappe.utils.escape_html(notes)}</p>" if notes else ""),
		assigned_to=record.owner,
		start_date=getdate(start),
		due_date=start,
		status="Todo",
		priority="High",
		reference_doctype=record.doctype,
		reference_docname=record.name,
	)
	if frappe.get_meta("CRM Task").has_field("task_type"):
		values["task_type"] = "Demo"
	return frappe.get_doc(values).insert(ignore_permissions=True).name


def _block(record, start):
	"""The demo's time on the owner's My Day, so it is no longer offered."""
	frappe.get_doc(
		doctype="OB Time Entry",
		user=record.owner,
		from_time=start,
		to_time=start + timedelta(minutes=setting("booking_slot_minutes")),
		title=_("Demo: {0}").format(record.organization or record.name),
		reference_doctype=record.doctype,
		reference_name=record.name,
		activity_type=frappe.get_cached_doc("FCRM Settings").get("crm_activity_type") or None,
	).insert(ignore_permissions=True)


def _move(record):
	if record.doctype == "CRM Deal":
		advance_to(record.name, "Demo / Process Audit")
		return
	lead = frappe.get_doc("CRM Lead", record.name)
	if lead.status in ("New", "Attempting Contact"):
		lead.status = "Connected"
	lead.lead_temperature = "Hot"
	lead.save(ignore_permissions=True)
