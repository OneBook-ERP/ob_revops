"""CRM API for booked meetings: the Meeting Types settings pane and the Demos page."""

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
