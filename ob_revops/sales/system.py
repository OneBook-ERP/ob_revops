"""Run a system step (the Won hand-off, a guest booking) as Administrator.

Customers, projects and contracts are made for the salesperson, who usually
holds none of those permissions, and some code we call (ob_projects'
create_project, ERPNext's customer bridge) checks the session user itself
rather than taking an ignore_permissions flag.
"""

from contextlib import contextmanager

import frappe


@contextmanager
def as_system():
	user = frappe.session.user
	if user == "Administrator":
		yield
		return
	frappe.set_user("Administrator")
	try:
		yield
	finally:
		frappe.set_user(user)
