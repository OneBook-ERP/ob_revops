"""Foundations' share of install and migrate: roles, permissions, money visibility
the index My Day leans on, and the starter workflow automations. Every step is idempotent and skips what other areas
have not built yet, so it runs on every migrate."""

import frappe

from ob_revops.foundations import permissions
from ob_revops.foundations.flows import ensure_starter_flows


def run():
	permissions.ensure_roles()
	permissions.apply_all()
	ensure_time_entry_index()
	ensure_starter_flows()


def ensure_time_entry_index():
	# My Day looks up a person's bookings on every load. The index is added here
	# rather than in ob_projects, which must not learn about this app's needs.
	frappe.db.add_index("OB Time Entry", ["user"])
