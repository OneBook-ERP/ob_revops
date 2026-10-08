"""Alerts from the cycle's checks.

Lead alerts go to CRM's own bell (CRM Notification, which links to the lead page);
campaign alerts go to Frappe's Notification Log, because CRM's bell can only
route to leads and deals. Both skip a message the user already has, so a daily
check doesn't stack the same alert every day.
"""

import frappe

FROM_USER = "Administrator"


def notify_lead_user(user, lead, text):
	if not user or not frappe.db.get_value("User", user, "enabled"):
		return
	values = {
		"doctype": "CRM Notification",
		"from_user": FROM_USER,
		"to_user": user,
		"type": "Automation",
		"notification_text": text,
		"notification_type_doctype": "CRM Lead",
		"notification_type_doc": lead,
		"reference_doctype": "CRM Lead",
		"reference_name": lead,
	}
	if frappe.db.exists("CRM Notification", {k: v for k, v in values.items() if k != "doctype"}):
		return
	frappe.get_doc(values).insert(ignore_permissions=True)


def notify_doc_user(user, doctype, name, subject):
	if not user or not frappe.db.get_value("User", user, "enabled"):
		return
	if frappe.db.exists(
		"Notification Log", {"for_user": user, "document_type": doctype, "document_name": name, "subject": subject}
	):
		return
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": user,
			"from_user": FROM_USER,
			"type": "Alert",
			"document_type": doctype,
			"document_name": name,
			"subject": subject,
		}
	).insert(ignore_permissions=True)


def sales_managers():
	return _users_with_role("Sales Manager")


def marketing_managers():
	return _users_with_role("Marketing Manager") or sales_managers()


def _users_with_role(role):
	users = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent", distinct=True)
	return [
		user
		for user in users
		if user not in ("Administrator", "Guest") and frappe.db.get_value("User", user, "enabled")
	]
