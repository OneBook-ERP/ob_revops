"""Shared builders for the marketing cycle tests."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, today


def make_campaign(**values):
	name = f"Cycle Test {frappe.generate_hash(length=6)}"
	doc = frappe.get_doc(
		{
			"doctype": "UTM Campaign",
			"name": name,
			"slug": frappe.scrub(name),
			"start_date": add_days(today(), -10),
			"end_date": add_days(today(), 20),
			**values,
		}
	)
	return doc.insert(ignore_permissions=True)


def make_lead(**values):
	lead = frappe.get_doc(
		{
			"doctype": "CRM Lead",
			"first_name": "Cycle",
			"last_name": frappe.generate_hash(length=6),
			"source": "Cold Call",
			**values,
		}
	)
	return lead.insert(ignore_permissions=True)


def mql_lead(**values):
	return make_lead(icp_fit="A - Ideal", lead_temperature="Hot", **values)


def with_spend(amounts):
	"""Spend per campaign without needing the marketing area's Ad Spend Daily."""
	return patch("ob_revops.cycle.measure.spend_by_campaign", return_value=amounts)


def make_user(email, roles=("Sales User",)):
	if not frappe.db.exists("User", email):
		user = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0})
		user.insert(ignore_permissions=True)
		user.add_roles(*[role for role in roles if frappe.db.exists("Role", role)])
	return email


def crm_notifications(user, lead):
	return frappe.get_all(
		"CRM Notification",
		filters={"to_user": user, "notification_type_doc": lead, "type": "Automation"},
		pluck="notification_text",
	)
