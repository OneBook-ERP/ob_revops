"""Cycle settings from FCRM Settings, with the defaults applied.

A single doctype keeps stored values over custom-field defaults (see CLAUDE.md),
so on a site that had FCRM Settings before these fields existed they read empty;
an empty or zero value means the default rather than "off".
"""

import frappe
from frappe.utils import cint, flt

DEFAULTS = {
	"handoff_sla_hours": 24,
	"reengage_after_days": 14,
	"pacing_tolerance_pct": 20,
}


def get(fieldname):
	value = frappe.get_cached_doc("FCRM Settings").get(fieldname)
	if fieldname in DEFAULTS:
		number = flt(value) if fieldname == "pacing_tolerance_pct" else cint(value)
		return number or DEFAULTS[fieldname]
	return value
