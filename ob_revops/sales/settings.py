"""Sales-cycle settings on FCRM Settings, with the defaults applied in code.

FCRM Settings is a single that already has stored values, so Frappe never fills
these fields from their defaults on existing sites (see CLAUDE.md). An empty
value means "use the default".
"""

import frappe
from frappe.utils import cint, flt

DEFAULTS = {
	"max_contact_attempts": 5,
	"discount_approval_threshold": 10,
	"winback_days": 90,
	"hosting_term_months": 12,
	"renewal_notice_days": 30,
	"commission_base": "Implementation Fee",
	"booking_day_start": "10:00:00",
	"booking_day_end": "18:00:00",
	"booking_working_days": "Mon,Tue,Wed,Thu,Fri,Sat",
	"booking_slot_minutes": 45,
	"booking_days_ahead": 14,
	"booking_min_notice_hours": 12,
}


def setting(fieldname):
	value = frappe.get_cached_doc("FCRM Settings").get(fieldname)
	default = DEFAULTS.get(fieldname)
	if isinstance(default, int):
		return cint(value) or default
	if isinstance(default, float):
		return flt(value) or default
	return value or default
