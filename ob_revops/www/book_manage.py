"""The visitor's own page for a booking: /book/manage?t=<manage token>."""

import frappe
from frappe.utils import get_system_timezone

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.title = "Your meeting · Onebook"
	context.config = frappe.as_json({"mode": "manage", "siteTz": get_system_timezone(), "minutes": 30}, indent=None)
	return context
