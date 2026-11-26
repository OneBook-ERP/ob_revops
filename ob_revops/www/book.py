"""The public booking page: /book/<slug> (website_route_rules in hooks.py)."""

import frappe
from frappe.sessions import get_csrf_token
from frappe.utils import get_system_timezone

from ob_revops.sales.booking_page import asset_version, meeting_type

LOCATIONS = {"Google Meet": "Google Meet", "Phone": "Phone call", "Office": "At our office", "Fixed link": "Video call"}

no_cache = 1


def get_context(context):
	meeting = meeting_type(frappe.form_dict.slug)
	_allow_embedding(meeting)
	context.no_cache = 1
	context.asset_version = asset_version()
	context.title = f"{meeting.title} · Onebook"
	context.meeting = frappe._dict(
		slug=meeting.slug,
		title=meeting.title,
		minutes=meeting.minutes,
		location=LOCATIONS.get(meeting.location, meeting.location),
		headline=meeting.headline,
		pitch=meeting.pitch,
		bullets=[line.strip() for line in (meeting.bullets or "").splitlines() if line.strip()],
		testimonial=meeting.testimonial,
		hosts=[frappe.utils.get_fullname(row.user).split(" ")[0] for row in meeting.hosts],
		ask_staff_size=meeting.ask_staff_size,
		ask_current_system=meeting.ask_current_system,
		ask_notes=meeting.ask_notes,
	)
	context.consent_wording = frappe.db.get_single_value("FCRM Settings", "consent_wording") or (
		"I agree that Onebook may contact me about this meeting and its services."
	)
	context.config = frappe.as_json(
		{
			"mode": "book",
			"slug": meeting.slug,
			"title": meeting.title,
			"minutes": meeting.minutes,
			"siteTz": get_system_timezone(),
			"csrf": get_csrf_token() if frappe.session.user != "Guest" else "",
		},
		indent=None,
	)
	return context


def _allow_embedding(meeting):
	"""The website frames this page; only the sites the meeting type lists may."""
	sites = [line.strip() for line in (meeting.embed_domains or "").splitlines() if line.strip()]
	frappe.local.response_headers = getattr(frappe.local, "response_headers", None) or frappe._dict()
	frappe.local.response_headers["Content-Security-Policy"] = " ".join(["frame-ancestors 'self'", *sites])
