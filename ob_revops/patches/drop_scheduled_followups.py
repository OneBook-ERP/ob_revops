import frappe

# Speed to lead and win-back run as CRM Workflow Automations (foundations.flows);
# their settings and the alert stamp they needed are gone.
FIELDS = ("CRM Lead-speed_alerted_on", "FCRM Settings-speed_to_lead_minutes", "FCRM Settings-winback_days")


def execute():
	for name in FIELDS:
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True)
