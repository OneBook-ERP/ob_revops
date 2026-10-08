"""Tell someone something, in CRM's bell and by email unless they muted email.

CRM's notification panel routes every item to a lead or a deal, so an in-app
notice needs one of those as its reference; anything else goes by email only.
"""

import frappe
from frappe.desk.doctype.notification_settings.notification_settings import is_email_notifications_enabled

ROUTED_DOCTYPES = ("CRM Lead", "CRM Deal")


def notify(
	to_user,
	text,
	reference_doctype=None,
	reference_name=None,
	about_doctype=None,
	about_name=None,
	kind="Task",
	email_subject=None,
	email_body=None,
):
	if not to_user or not frappe.db.get_value("User", to_user, "enabled"):
		return
	if reference_doctype in ROUTED_DOCTYPES and reference_name:
		frappe.get_doc(
			doctype="CRM Notification",
			from_user="Administrator",
			to_user=to_user,
			type=kind,
			message=frappe.utils.strip_html(text),
			notification_text=text,
			notification_type_doctype=about_doctype or reference_doctype,
			notification_type_doc=str(about_name or reference_name),
			reference_doctype=reference_doctype,
			reference_name=reference_name,
		).insert(ignore_permissions=True)
	if email_subject and is_email_notifications_enabled(to_user):
		send_email(to_user, email_subject, email_body or text, about_doctype or reference_doctype, about_name or reference_name)


def send_email(to_user, subject, body, reference_doctype=None, reference_name=None):
	try:
		frappe.sendmail(
			recipients=[to_user],
			subject=subject,
			message=body,
			reference_doctype=reference_doctype,
			reference_name=reference_name,
		)
	except frappe.OutgoingEmailError:
		# No outgoing account on this site yet: the bell still works, so carry on.
		frappe.log_error("OB RevOps reminders: no outgoing email account")


def crm_link(doctype, name):
	path = {"CRM Lead": "leads", "CRM Deal": "deals"}.get(doctype)
	return frappe.utils.get_url(f"/crm/{path}/{name}" if path else "/crm/tasks")
