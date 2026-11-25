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
		"columns": [
			{
				"name": "ob_sales_column",
				"fields": ["contact_attempts", "referral_partner", "referred_by_customer"],
			}
		],
	},
}

# The partner page reuses CRM's side panel, which reads a Side Panel layout like a
# lead's; made once, then edited in CRM like any other layout.
PARTNER_SIDE_PANEL = [
	{
		"label": "Partnership",
		"name": "partnership_section",
		"opened": True,
		"columns": [
			{
				"name": "partnership_column",
				"fields": [
					"partner_category",
					"partner_kind",
					"profession",
					"partner_status",
					"partner_owner",
					"referral_code",
				],
			}
		],
	},
	{
		"label": "Payout",
		"name": "payout_section",
		"opened": True,
		"columns": [
			{
				"name": "payout_column",
				"fields": [
					"payout_basis",
					"commission_rate",
					"payout_amount",
					"agreement_signed_on",
					"agreement_valid_until",
				],
			}
		],
	},
	{
		"label": "Contact",
		"name": "contact_section",
		"opened": True,
		"columns": [
			{
				"name": "contact_column",
				"fields": ["partner_email", "partner_mobile", "territory", "crm_organization", "crm_lead"],
			}
		],
	},
]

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
	async onLoad() {
		if (this.doc.__newDocument) return
		this.actions.push({ label: __('Copy demo booking link'), onClick: () => this.copyBookingLink() })
		// Only people who can create a Sales Partner see Make partner.
		if (this.doc.custom_lead_type === 'Partner' && (await call('ob_revops.sales.partners.can_create'))) {
			this.actions.push({ label: __('Make partner'), onClick: () => this.makePartner() })
		}
	}
	makePartner() {
		call('ob_revops.sales.partners.make_partner', { lead: this.doc.name })
			.then((partner) => router.push({ name: 'Partners', params: { partner } }))
			.catch((e) => toast.error(e.messages?.[0] || e.message || __('Could not make the partner')))
	}
	copyBookingLink() {
		call('ob_revops.sales.booking.get_booking_link', { doctype: 'CRM Lead', name: this.doc.name })
			.then((link) => navigator.clipboard.writeText(link).then(() => toast.success(__('Booking link copied'))))
	}
}""",
}


def after_migrate():
	"""Each step on its own. atom ended up with none of the later steps' records (the
	lead and deal form scripts, the partner side panel) and no error to say why. A
	failing step is rolled back, logged and named in the migrate output; the rest
	still run."""
	failed = []
	steps = (
		ensure_bridge_fields,
		ensure_project_template,
		ensure_side_panels,
		ensure_partner_side_panel,
		ensure_form_scripts,
		ensure_meeting_type,
	)
	for step in steps:
		frappe.db.savepoint("ob_sales_setup")
		try:
			step()
		except Exception:
			_undo_step()
			frappe.log_error(title=f"ob_revops sales setup: {step.__name__} failed")
			failed.append(step.__name__)
	if failed:
		print(f"ob_revops sales setup: {', '.join(failed)} failed; see Error Log. Other steps ran.")
	return failed


DEFAULT_MEETING_TYPE = "free-process-audit"


def ensure_meeting_type():
	"""The Calendly booking it replaces: a 30-minute Free Process Audit. Made once, with
	no hosts, so the page says it isn't taking bookings until someone is chosen."""
	if frappe.db.count("Meeting Type"):
		return None
	from ob_revops.sales.settings import setting

	frappe.get_doc(
		{
			"doctype": "Meeting Type",
			"title": "Free Process Audit",
			"slug": DEFAULT_MEETING_TYPE,
			"minutes": 30,
			"buffer_minutes": 15,
			"host_mode": "Round robin",
			"min_notice_hours": setting("booking_min_notice_hours"),
			"days_ahead": setting("booking_days_ahead"),
			"offer": "Process Audit" if frappe.db.exists("Lead Offer", "Process Audit") else None,
			"headline": "Your ERP, built and run by one team",
			"pitch": "In 30 minutes we map how you run stock, billing and costing today, and show where ERPNext fixes them. Free, no slides.",
			"bullets": "4–12 week go-live\n99.95% uptime hosting\nNo AMC, unlimited users",
			"embed_domains": "https://onebook.app\nhttps://www.onebook.app",
		}
	).insert(ignore_permissions=True)
	return DEFAULT_MEETING_TYPE


def _undo_step():
	# A step that committed has released the savepoint; there is nothing left to undo.
	try:
		frappe.db.rollback(save_point="ob_sales_setup")
	except Exception:
		pass


def ensure_project_template():
	if frappe.db.exists("Project Template", DEFAULT_TEMPLATE):
		return
	rows = []
	for subject, start, duration in TEMPLATE_TASKS:
		task = frappe.get_doc(
			doctype="Task", subject=subject, is_template=1, start=start, duration=duration
		).insert(ignore_permissions=True)
		rows.append({"task": task.name, "subject": subject})
	frappe.get_doc(doctype="Project Template", name=DEFAULT_TEMPLATE, tasks=rows).insert(
		ignore_permissions=True
	)


def ensure_side_panels():
	from ob_revops.setup import _load_layout, _save_layout

	for doctype, section in SIDE_PANEL.items():
		layout = _load_layout(f"{doctype}-Side Panel")
		if layout is None or any(s.get("name") == section["name"] for s in layout):
			continue
		_save_layout(f"{doctype}-Side Panel", [*layout, section])


def ensure_partner_side_panel():
	from ob_revops.setup import _load_layout, _save_layout, add_fields

	name = "Sales Partner-Side Panel"
	if frappe.db.exists("CRM Fields Layout", name):
		# The referral code is the utm_source on the partner's links (marketing.touch).
		layout = _load_layout(name)
		if layout is not None and add_fields(layout, [("referral_code", "partner_owner")]):
			_save_layout(name, layout)
		return
	frappe.get_doc(
		{
			"doctype": "CRM Fields Layout",
			"dt": "Sales Partner",
			"type": "Side Panel",
			"layout": frappe.as_json(PARTNER_SIDE_PANEL),
		}
	).insert(ignore_permissions=True)


def ensure_form_scripts():
	for doctype, script in FORM_SCRIPTS.items():
		name = f"OB RevOps Sales Cycle ({doctype})"
		if frappe.db.exists("CRM Form Script", name):
			frappe.db.set_value("CRM Form Script", name, "script", script)
			continue
		frappe.get_doc(
			doctype="CRM Form Script", name=name, dt=doctype, view="Form", enabled=1, script=script
		).insert(ignore_permissions=True)
