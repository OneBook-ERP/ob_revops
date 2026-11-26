"""The visitor's own page for a booking: /book/manage?t=<manage token>."""

import frappe
from frappe.utils import get_system_timezone

from ob_revops.sales.booking_page import asset_version

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.asset_version = asset_version()
	context.title = "Your meeting · Onebook"
	context.config = frappe.as_json({"mode": "manage", "siteTz": get_system_timezone(), "minutes": 30}, indent=None)
	return context
