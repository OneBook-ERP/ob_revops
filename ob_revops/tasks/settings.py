import frappe

from ob_revops.tasks.constants import SETTING_DEFAULTS


def setting(fieldname):
	"""A task setting from FCRM Settings, or its default when the site never stored one."""
	value = frappe.db.get_single_value("FCRM Settings", fieldname)
	stored = frappe.db.exists("Singles", {"doctype": "FCRM Settings", "field": fieldname})
	return value if stored else SETTING_DEFAULTS.get(fieldname)
