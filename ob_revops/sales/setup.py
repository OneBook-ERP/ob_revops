"""Sales-cycle setup, run after every migrate. Creates only what is missing, so
edits made in the UI survive."""

import frappe

from ob_revops.sales.customer import ensure_bridge_fields

DEFAULT_TEMPLATE = "OneBook Implementation"
# (subject, starts on day, takes days)
TEMPLATE_TASKS = [
	("Kickoff call and project plan", 0, 2),
	("Requirement study and process mapping", 2, 7),
	("Masters and opening balances migration", 9, 10),
	("Configuration and print formats", 9, 14),
	("User training", 23, 5),
	("UAT and sign-off", 28, 5),
	("Go-live and hypercare", 33, 14),
]

SIDE_PANEL = {
	"CRM Deal": {
		"label": "Sales Cycle",
		"name": "ob_sales_section",
		"opened": False,
		"columns": [
			{
				"name": "ob_sales_column",
				"fields": [
					"discount_approval",
					"referral_partner",
					"commission_rate",
					"commission_amount",
					"won_project",
					"renewal_date",
					"churned",
					"expansion_of",
				],
			}
		],
	},
	"CRM Lead": {
		"label": "Cadence & Partner",
		"name": "ob_sales_section",
		"opened": True,
		"columns": [{"name": "ob_sales_column", "fields": ["contact_attempts", "referral_partner", "referred_by_customer"]}],
	},
}

FORM_SCRIPTS = {
	"CRM Deal": """class CRMDeal {
	onLoad() {
		if (this.doc.__newDocument) return
		this.actions.push({
			label: __('Sales Cycle'),
			onClick: () => router.push({ name: 'Sales Cycle', params: { deal: this.doc.name } }),
		})
		this.actions.push({ label: __('Copy demo booking link'), onClick: () => this.copyBookingLink() })
	}
	copyBookingLink() {
		call('ob_revops.sales.booking.get_booking_link', { doctype: 'CRM Deal', name: this.doc.name })
			.then((link) => navigator.clipboard.writeText(link).then(() => toast.success(__('Booking link copied'))))
	}
}""",
	"CRM Lead": """class CRMLead {
	onLoad() {
		if (this.doc.__newDocument) return
		this.actions.push({ label: __('Log call attempt'), onClick: () => this.logAttempt() })
		this.actions.push({ label: __('Copy demo booking link'), onClick: () => this.copyBookingLink() })
	}
	logAttempt() {
		call('ob_revops.sales.cadence.log_attempt', { lead: this.doc.name }).then((r) => {
			toast.success(__('Attempt {0} logged', [r.contact_attempts]))
		})
	}
	copyBookingLink() {
		call('ob_revops.sales.booking.get_booking_link', { doctype: 'CRM Lead', name: this.doc.name })
			.then((link) => navigator.clipboard.writeText(link).then(() => toast.success(__('Booking link copied'))))
	}
}""",
}


def after_migrate():
	ensure_bridge_fields()
	ensure_project_template()
	ensure_side_panels()
	ensure_form_scripts()


def ensure_project_template():
	if frappe.db.exists("Project Template", DEFAULT_TEMPLATE):
		return
	rows = []
	for subject, start, duration in TEMPLATE_TASKS:
		task = frappe.get_doc(
			doctype="Task", subject=subject, is_template=1, start=start, duration=duration
		).insert(ignore_permissions=True)
		rows.append({"task": task.name, "subject": subject})
	frappe.get_doc(doctype="Project Template", name=DEFAULT_TEMPLATE, tasks=rows).insert(ignore_permissions=True)


def ensure_side_panels():
	from ob_revops.setup import _load_layout, _save_layout

	for doctype, section in SIDE_PANEL.items():
		layout = _load_layout(f"{doctype}-Side Panel")
		if layout is None or any(s.get("name") == section["name"] for s in layout):
			continue
		_save_layout(f"{doctype}-Side Panel", [*layout, section])


def ensure_form_scripts():
	for doctype, script in FORM_SCRIPTS.items():
		name = f"OB RevOps Sales Cycle ({doctype})"
		if frappe.db.exists("CRM Form Script", name):
			frappe.db.set_value("CRM Form Script", name, "script", script)
			continue
		frappe.get_doc(
			doctype="CRM Form Script", name=name, dt=doctype, view="Form", enabled=1, script=script
		).insert(ignore_permissions=True)
