"""The per-lead booking link: "Copy demo booking link" on a lead or deal.

Each lead or deal gets an unguessable `booking_key`; the link opens the public
booking page (`sales.booking_page`) for the default meeting type, and a booking
made through it is for that record, presented by its owner when they host the type.
"""

import frappe
from frappe import _

from ob_revops.sales.setup import DEFAULT_MEETING_TYPE

BOOKABLE = ("CRM Deal", "CRM Lead")
OWNER_FIELD = {"CRM Deal": "deal_owner", "CRM Lead": "lead_owner"}


# POST: the first call writes the record's key, and Frappe rolls back writes in a GET.
@frappe.whitelist(methods=["POST"])
def get_booking_link(doctype, name):
	from ob_revops.sales.booking_mail import public_url

	if doctype not in BOOKABLE:
		frappe.throw(_("Only leads and deals have a booking link."))
	frappe.get_doc(doctype, name).check_permission("read")
	return public_url(f"/book/{default_slug()}?k={booking_key(doctype, name)}")


def default_slug():
	"""The seeded Free Process Audit, else the first active meeting type."""
	if frappe.db.get_value("Meeting Type", {"slug": DEFAULT_MEETING_TYPE, "active": 1}):
		return DEFAULT_MEETING_TYPE
	return frappe.db.get_value("Meeting Type", {"active": 1}, "slug", order_by="creation asc") or DEFAULT_MEETING_TYPE


def booking_key(doctype, name):
	key = frappe.db.get_value(doctype, name, "booking_key")
	if not key:
		key = frappe.generate_hash(length=24)
		frappe.db.set_value(doctype, name, "booking_key", key, update_modified=False)
	return key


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
