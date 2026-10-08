import frappe
from frappe.website.utils import get_boot_data


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/revops/my-day"
		raise frappe.Redirect

	context.no_cache = 1
	context.boot = get_boot_data()
	context.boot["csrf_token"] = frappe.sessions.get_csrf_token()
