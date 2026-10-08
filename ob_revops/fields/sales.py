"""Fields the sales cycle adds: call cadence, proposal and approval, hand-off,
renewals, expansion, partners, demo booking, and the sales-cycle settings."""


def get_custom_fields():
	return {
		"CRM Lead": _chain(_lead_fields(), "revisit_on"),
		"CRM Deal": _chain(_deal_fields(), "competitor"),
		"FCRM Settings": _chain(_settings_fields(), "icp_rules"),
	}


def _lead_fields():
	return [
		{
			"fieldname": "contact_attempts",
			"fieldtype": "Int",
			"label": "Contact Attempts",
			"read_only": 1,
			"no_copy": 1,
			"description": "Logged call attempts. Past the limit in Settings, the lead is suggested for Disqualified (Unresponsive).",
		},
		{"fieldname": "last_attempt_on", "fieldtype": "Datetime", "label": "Last Attempt On", "read_only": 1, "no_copy": 1},
		*_partner_fields(),
		_booking_key(),
	]


def _deal_fields():
	return [
		{"fieldname": "sales_tab", "fieldtype": "Tab Break", "label": "Sales Cycle"},
		{"fieldname": "proposal_section", "fieldtype": "Section Break", "label": "Proposal"},
		{"fieldname": "proposal_quotation", "fieldtype": "Link", "label": "Proposal", "options": "Quotation", "read_only": 1, "no_copy": 1},
		{"fieldname": "proposal_discount", "fieldtype": "Percent", "label": "Proposal Discount", "read_only": 1, "no_copy": 1},
		{"fieldname": "proposal_col", "fieldtype": "Column Break"},
		{
			"fieldname": "discount_approval",
			"fieldtype": "Select",
			"label": "Discount Approval",
			"options": "\nNot Needed\nPending\nApproved\nRejected",
			"read_only": 1,
			"no_copy": 1,
		},
		{"fieldname": "discount_approved_by", "fieldtype": "Link", "label": "Discount Decided By", "options": "User", "read_only": 1, "no_copy": 1},
		{"fieldname": "discount_approved_on", "fieldtype": "Datetime", "label": "Discount Decided On", "read_only": 1, "no_copy": 1},
		{"fieldname": "contract", "fieldtype": "Link", "label": "Contract", "options": "Contract", "read_only": 1, "no_copy": 1},
		{"fieldname": "handoff_section", "fieldtype": "Section Break", "label": "Hand-off and Hosting"},
		{"fieldname": "won_project", "fieldtype": "Link", "label": "Implementation Project", "options": "Project", "read_only": 1, "no_copy": 1},
		{"fieldname": "hosting_start", "fieldtype": "Date", "label": "Hosting Start", "no_copy": 1},
		{"fieldname": "renewal_date", "fieldtype": "Date", "label": "Hosting Renewal", "no_copy": 1},
		{"fieldname": "mrr_at_win", "fieldtype": "Currency", "label": "MRR at Win", "options": "currency", "read_only": 1, "no_copy": 1},
		{"fieldname": "handoff_col", "fieldtype": "Column Break"},
		{"fieldname": "churned", "fieldtype": "Check", "label": "Churned", "no_copy": 1},
		{"fieldname": "churned_on", "fieldtype": "Date", "label": "Churned On", "no_copy": 1, "depends_on": "churned"},
		{"fieldname": "churn_reason", "fieldtype": "Small Text", "label": "Churn Reason", "no_copy": 1, "depends_on": "churned"},
		{"fieldname": "renewal_task", "fieldtype": "Link", "label": "Renewal Task", "options": "CRM Task", "read_only": 1, "no_copy": 1},
		{"fieldname": "winback_task", "fieldtype": "Link", "label": "Win-back Task", "options": "CRM Task", "read_only": 1, "no_copy": 1},
		{"fieldname": "expansion_section", "fieldtype": "Section Break", "label": "Expansion and Partner"},
		{
			"fieldname": "expansion_of",
			"fieldtype": "Link",
			"label": "Expansion Of",
			"options": "CRM Deal",
			"description": "The won deal this upsell grows. Counts toward that customer's net revenue retention.",
		},
		*_partner_fields(),
		{"fieldname": "commission_amount", "fieldtype": "Currency", "label": "Partner Commission", "options": "currency", "read_only": 1, "no_copy": 1},
		_booking_key(),
	]


def _partner_fields():
	"""Same names on lead and deal, so CRM's conversion copies them."""
	return [
		{"fieldname": "referral_partner", "fieldtype": "Link", "label": "Referral Partner", "options": "Sales Partner"},
		{"fieldname": "referred_by_customer", "fieldtype": "Link", "label": "Referred By Customer", "options": "Customer"},
		{
			"fieldname": "commission_rate",
			"fieldtype": "Percent",
			"label": "Partner Commission %",
			"fetch_from": "referral_partner.commission_rate",
			"fetch_if_empty": 1,
		},
	]


def _booking_key():
	return {"fieldname": "booking_key", "fieldtype": "Data", "label": "Booking Key", "hidden": 1, "read_only": 1, "no_copy": 1}


def _settings_fields():
	return [
		{"fieldname": "sales_cycle_section", "fieldtype": "Section Break", "label": "Sales Cycle"},
		{"fieldname": "max_contact_attempts", "fieldtype": "Int", "label": "Suggest Unresponsive after attempts", "default": "5"},
		{"fieldname": "discount_approval_threshold", "fieldtype": "Percent", "label": "Discounts above this need Sales Manager approval", "default": "10"},
		{"fieldname": "winback_days", "fieldtype": "Int", "label": "Win-back reminder after a loss (days)", "default": "90"},
		{"fieldname": "hosting_term_months", "fieldtype": "Int", "label": "Hosting term (months)", "default": "12"},
		{"fieldname": "renewal_notice_days", "fieldtype": "Int", "label": "Renewal task before renewal (days)", "default": "30"},
		{
			"fieldname": "commission_base",
			"fieldtype": "Select",
			"label": "Partner commission is paid on",
			"options": "Implementation Fee\nFirst-Year Value",
			"default": "Implementation Fee",
		},
		{"fieldname": "sales_cycle_col", "fieldtype": "Column Break"},
		{"fieldname": "sales_company", "fieldtype": "Link", "label": "Company for proposals and contracts", "options": "Company"},
		{"fieldname": "handoff_project_template", "fieldtype": "Link", "label": "Implementation project template", "options": "Project Template"},
		{"fieldname": "handoff_project_owner", "fieldtype": "Link", "label": "Implementation project owner", "options": "User", "description": "Empty: the deal owner."},
		{"fieldname": "item_implementation", "fieldtype": "Link", "label": "Item: implementation fee", "options": "Item"},
		{"fieldname": "item_hosting", "fieldtype": "Link", "label": "Item: hosting (per month)", "options": "Item"},
		{"fieldname": "item_amc", "fieldtype": "Link", "label": "Item: support AMC (per year)", "options": "Item"},
		{"fieldname": "booking_section", "fieldtype": "Section Break", "label": "Demo Booking Page"},
		{"fieldname": "booking_day_start", "fieldtype": "Time", "label": "Bookable from", "default": "10:00:00"},
		{"fieldname": "booking_day_end", "fieldtype": "Time", "label": "Bookable until", "default": "18:00:00"},
		{"fieldname": "booking_working_days", "fieldtype": "Data", "label": "Bookable days", "default": "Mon,Tue,Wed,Thu,Fri,Sat"},
		{"fieldname": "booking_col", "fieldtype": "Column Break"},
		{"fieldname": "booking_slot_minutes", "fieldtype": "Int", "label": "Demo length (minutes)", "default": "45"},
		{"fieldname": "booking_days_ahead", "fieldtype": "Int", "label": "Bookable days ahead", "default": "14"},
		{"fieldname": "booking_min_notice_hours", "fieldtype": "Int", "label": "Minimum notice (hours)", "default": "12"},
	]


def _chain(fields, insert_after):
	for field in fields:
		field["insert_after"] = insert_after
		insert_after = field["fieldname"]
	return fields
