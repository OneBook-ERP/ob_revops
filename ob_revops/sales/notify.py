"""In-app notices through CRM's own bell (CRM Notification), never email."""

import frappe
from frappe.utils import escape_html


def notify(user, text, doctype, name):
	if not user or user == "Guest":
		return
	frappe.get_doc(
		doctype="CRM Notification",
		from_user=frappe.session.user if frappe.session.user != "Guest" else "Administrator",
		to_user=user,
		type="Automation",
		message=f"<div>{escape_html(text)}</div>",
		notification_text=text,
		reference_doctype=doctype,
		reference_name=name,
		notification_type_doctype=doctype,
		notification_type_doc=name,
	).insert(ignore_permissions=True)
