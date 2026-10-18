"""Who counts as a manager for RevOps screens, in one place."""

import frappe

SALES_MANAGERS = ("Sales Manager", "System Manager")
MARKETING_MANAGERS = ("Marketing Manager", "System Manager")
ANY_MANAGER = ("Sales Manager", "Marketing Manager", "System Manager")


def require_role(roles, message):
	if not set(roles) & set(frappe.get_roles()):
		frappe.throw(message, frappe.PermissionError)
