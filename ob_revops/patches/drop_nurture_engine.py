import frappe

# Nurture runs as CRM Workflow Automations and WhatsApp is onechat's; these were ours.
DOCTYPES = ("Nurture Enrollment", "Nurture Step", "Nurture Sequence", "WhatsApp Follow-up Template", "WhatsApp Click")


def execute():
	for doctype in DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			frappe.delete_doc("DocType", doctype, force=True, ignore_permissions=True)
	if frappe.db.exists("Custom Field", "FCRM Settings-whatsapp_number"):
		frappe.delete_doc("Custom Field", "FCRM Settings-whatsapp_number", ignore_permissions=True)
