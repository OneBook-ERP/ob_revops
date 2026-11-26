"""CRM API for booked meetings: the Meeting Types settings pane and the Demos page."""

from datetime import datetime, time, timedelta

import frappe
from frappe import _

from ob_revops.foundations.roles import SALES_MANAGERS, require_role
from ob_revops.sales.booking_mail import public_url

TYPE = "Meeting Type"
EDITABLE = (
	"title",
	"slug",
	"active",
	"minutes",
	"buffer_minutes",
	"offer",
	"host_mode",
	"min_notice_hours",
	"days_ahead",
	"max_per_host_per_day",
	"location",
	"location_detail",
	"ask_staff_size",
	"ask_current_system",
	"ask_notes",
	"headline",
	"pitch",
	"bullets",
	"testimonial",
	"remind_visitor_24h",
	"remind_visitor_1h",
	"remind_host_15m",
	"embed_domains",
)


@frappe.whitelist()
def get_meeting_types():
	frappe.has_permission(TYPE, "read", throw=True)
	rows = []
	for name in frappe.get_all(TYPE, order_by="creation asc", pluck="name"):
		doc = frappe.get_doc(TYPE, name)
		rows.append(
			{
				"name": doc.name,
				**{field: doc.get(field) for field in EDITABLE},
				"hosts": [row.user for row in doc.hosts],
				"also_invite": [row.user for row in doc.also_invite],
				"is_open": doc.is_open(),
				"link": public_url(f"/book/{doc.slug}"),
			}
		)
	return {
		"types": rows,
		"can_edit": bool(set(SALES_MANAGERS) & set(frappe.get_roles())),
		"users": frappe.get_all(
			"User", filters={"enabled": 1, "user_type": "System User"}, fields=["name", "full_name"], order_by="full_name asc", limit=500
		),
		"offers": frappe.get_all("Lead Offer", filters={"disabled": 0}, pluck="name"),
	}


@frappe.whitelist(methods=["POST"])
def save_meeting_type(values, name=None):
	require_role(SALES_MANAGERS, _("Only Sales Managers set up meeting types."))
	values = frappe.parse_json(values) if isinstance(values, str) else dict(values)
	doc = frappe.get_doc(TYPE, name) if name else frappe.new_doc(TYPE)
	for field in EDITABLE:
		if field in values:
			doc.set(field, values[field])
	if "hosts" in values:
		doc.set("hosts", [{"user": user} for user in values["hosts"] or []])
	if "also_invite" in values:
		doc.set("also_invite", [{"user": user} for user in values["also_invite"] or []])
	doc.save(ignore_permissions=True)
	return doc.name


@frappe.whitelist()
def embed_snippet(name):
	"""What the website pastes where the Calendly iframe was: the frame, plus a listener
	that sizes it to the page inside."""
	frappe.has_permission(TYPE, "read", throw=True)
	slug = frappe.db.get_value(TYPE, name, "slug")
	src = public_url(f"/book/{slug}")
	return (
		f'<iframe id="onebook-booking" src="{src}" style="width:100%;border:0;min-height:640px" '
		f'title="Book a meeting with Onebook"></iframe>\n'
		"<script>\n"
		"  // Pass this page's UTM tags to the booking page, then size the frame to it.\n"
		"  (function () {\n"
		"    var frame = document.getElementById('onebook-booking');\n"
		"    if (location.search) frame.src += (frame.src.indexOf('?') < 0 ? '?' : '&') + location.search.slice(1);\n"
		"    window.addEventListener('message', function (e) {\n"
		"      if (e.data && e.data.type === 'onebook-booking-height') frame.style.height = e.data.height + 'px';\n"
		"    });\n"
		"  })();\n"
		"</script>"
	)


BOOKING = "Booking"
MANAGERS = ("Sales Manager", "System Manager")
ACTIONS = ("reschedule", "cancel", "held", "no_show", "add_person", "send_reschedule_link")
LIST_LIMIT = 200


@frappe.whitelist()
def get_bookings(start=None, end=None, host=None, view="week", bucket=None):
	"""The Demos page: a week (start..end) or a list bucket (upcoming, today, past,
	cancelled). Sales Users see bookings they attend (permission_query_conditions)."""
	now = frappe.utils.now_datetime()
	filters = {}
	order = "starts_on asc"
	if view == "list":
		day_start = datetime.combine(now.date(), time.min)
		filters = {
			"upcoming": {"starts_on": [">=", now], "status": ["in", ("Booked", "Rescheduled")]},
			"today": {"starts_on": ["between", [day_start, day_start + timedelta(days=1, seconds=-1)]], "status": ["!=", "Cancelled"]},
			"past": {"starts_on": ["<", now], "status": ["!=", "Cancelled"]},
			"cancelled": {"status": "Cancelled"},
		}.get(bucket or "upcoming", {})
		order = "starts_on desc" if bucket in ("past", "cancelled") else order
	else:
		first = datetime.combine(frappe.utils.getdate(start), time.min)
		last = datetime.combine(frappe.utils.getdate(end), time.max)
		filters = {"starts_on": ["between", [first, last]], "status": ["!=", "Cancelled"]}
	if host:
		filters["host"] = host
	rows = frappe.get_list(
		BOOKING,
		filters=filters,
		fields=[
			"name",
			"meeting_type",
			"status",
			"starts_on",
			"ends_on",
			"host",
			"visitor_name",
			"visitor_email",
			"visitor_mobile",
			"visitor_company",
			"reference_doctype",
			"reference_name",
			"meet_link",
			"answers",
		],
		order_by=order,
		limit=LIST_LIMIT,
	)
	attendees = {}
	for row in frappe.get_all(
		"Booking Attendee",
		filters={"parent": ["in", [r.name for r in rows] or [""]], "parenttype": BOOKING},
		fields=["parent", "user", "role"],
		order_by="idx asc",
	):
		attendees.setdefault(row.parent, []).append({"user": row.user, "role": row.role})
	return [
		{
			**row,
			"title": frappe.get_cached_value("Meeting Type", row.meeting_type, "title"),
			"company": row.visitor_company,
			"answers": frappe.parse_json(row.answers) if row.answers else {},
			"attendees": attendees.get(row.name, []),
			"route": f"/crm/{'deals' if row.reference_doctype == 'CRM Deal' else 'leads'}/{row.reference_name}",
			"past": frappe.utils.get_datetime(row.starts_on) < now,
		}
		for row in rows
	]


@frappe.whitelist(methods=["POST"])
def act(name, action, **kwargs):
	from ob_revops.sales import booking_mail, bookings

	if action not in ACTIONS:
		frappe.throw(_("Unknown action."))
	frappe.get_doc(BOOKING, name).check_permission("write")
	if action == "reschedule":
		return bookings.reschedule(name, kwargs.get("start"), by="host").name
	if action == "cancel":
		return bookings.cancel(name, by="host", reason=kwargs.get("reason")).name
	if action in ("held", "no_show"):
		return bookings.mark_outcome(name, "Held" if action == "held" else "No-show").name
	if action == "add_person":
		return bookings.add_person(name, kwargs.get("user")).name
	booking_mail.send_reschedule_link(frappe.get_doc(BOOKING, name))
	return name


def booking_query(user):
	"""permission_query_conditions for Booking: reps see the meetings they attend."""
	user = user or frappe.session.user
	if set(MANAGERS) & set(frappe.get_roles(user)):
		return ""
	return (
		"exists (select 1 from `tabBooking Attendee` attendee where attendee.parent = `tabBooking`.name "
		f"and attendee.parenttype = 'Booking' and attendee.user = {frappe.db.escape(user)})"
	)


def booking_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if set(MANAGERS) & set(frappe.get_roles(user)):
		return True
	return any(row.user == user for row in doc.attendees)
