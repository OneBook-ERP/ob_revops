import frappe

from ob_revops.setup import ensure_activity_type, ensure_custom_fields


def execute():
	# seed_settings already ran on existing sites, so the two My Day settings
	# added after it need their defaults written here.
	ensure_custom_fields()
	settings = frappe.get_single("FCRM Settings")
	settings.closing_window_days = settings.closing_window_days or 14
	settings.crm_activity_type = settings.crm_activity_type or ensure_activity_type()
	settings.save(ignore_permissions=True)
