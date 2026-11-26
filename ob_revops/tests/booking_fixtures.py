"""Hosts and meeting types for the booking tests."""

import frappe

from ob_revops.tests.test_my_day import make_salesperson


def make_host(suffix=None):
	"""A Sales User with an Employee and Projects User: what a demo host needs."""
	return make_salesperson(suffix or frappe.generate_hash(length=6))


def make_type(hosts=(), host_mode="Round robin", **values):
	slug = values.pop("slug", f"test-{frappe.generate_hash(length=8)}")
	doc = frappe.get_doc(
		{
			"doctype": "Meeting Type",
			"title": values.pop("title", "Test Audit"),
			"slug": slug,
			"host_mode": host_mode,
			"minutes": 30,
			"buffer_minutes": 0,
			"min_notice_hours": 0,
			"days_ahead": 14,
			"max_per_host_per_day": 8,
			"hosts": [{"user": user} for user in hosts],
			**values,
		}
	)
	return doc.insert(ignore_permissions=True)
