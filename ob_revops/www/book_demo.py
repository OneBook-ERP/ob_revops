"""The old per-lead booking page, kept so links already sent still work."""

import frappe

from ob_revops.sales.booking import default_slug
from ob_revops.sales.booking_mail import public_url


def get_context(context):
	key = frappe.form_dict.k or ""
	frappe.local.flags.redirect_location = public_url(f"/book/{default_slug()}" + (f"?k={key}" if key else ""))
	raise frappe.Redirect
