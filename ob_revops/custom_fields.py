"""Everything this app adds to CRM's and Frappe's doctypes.

Lead and Deal carry the attribution fields under identical names on purpose:
CRM's lead -> deal conversion copies every field whose name exists on both
(crm_lead.create_deal / get_deal_fieldname), so no copy code is needed.
"""

from ob_revops.defaults import CHANNEL_GROUPS, COMPETITORS, ICP_FITS

def _select(options):
	return "\n" + "\n".join(options)

def _attribution(insert_after):
	"""Fields shared by CRM Lead and CRM Deal, in display order."""
	fields = [
		# Its own tab: lost_notes, the anchor, closes CRM's "Lost Details" tab.
		{"fieldname": "revops_tab", "fieldtype": "Tab Break", "label": "Fit & Attribution"},
		{"fieldname": "revops_section", "fieldtype": "Section Break"},
		{"fieldname": "icp_fit", "fieldtype": "Select", "label": "ICP Fit", "options": _select(ICP_FITS)},
		{"fieldname": "offer", "fieldtype": "Link", "label": "Offer", "options": "Lead Offer"},
		{"fieldname": "campaign", "fieldtype": "Link", "label": "Campaign", "options": "UTM Campaign"},
		{"fieldname": "revops_col_1", "fieldtype": "Column Break"},
		{
			"fieldname": "mql",
			"fieldtype": "Check",
			"label": "Became MQL",
			"read_only": 1,
			"description": "Set the first time ICP fit is A/B and intent Warm/Hot. Never cleared.",
		},
		{"fieldname": "mql_on", "fieldtype": "Datetime", "label": "MQL On", "read_only": 1},
		{"fieldname": "heard_about_us", "fieldtype": "Small Text", "label": "How They Heard About Us"},
		{"fieldname": "touch_section", "fieldtype": "Section Break", "label": "Touch Data", "collapsible": 1},
		{"fieldname": "utm_source", "fieldtype": "Data", "label": "UTM Source"},
		{"fieldname": "utm_medium", "fieldtype": "Data", "label": "UTM Medium"},
		{"fieldname": "utm_campaign", "fieldtype": "Data", "label": "UTM Campaign"},
		{"fieldname": "utm_content", "fieldtype": "Data", "label": "UTM Content"},
		{"fieldname": "utm_term", "fieldtype": "Data", "label": "UTM Term"},
		{"fieldname": "landing_page", "fieldtype": "Small Text", "label": "Landing Page"},
		{"fieldname": "referrer", "fieldtype": "Small Text", "label": "Referrer"},
		{"fieldname": "touch_col_1", "fieldtype": "Column Break"},
		{"fieldname": "gclid", "fieldtype": "Data", "label": "Google Click ID"},
		{"fieldname": "fbclid", "fieldtype": "Data", "label": "Meta Click ID"},
		{"fieldname": "li_fat_id", "fieldtype": "Data", "label": "LinkedIn Click ID"},
		{"fieldname": "fbc", "fieldtype": "Data", "label": "Meta Click Cookie (fbc)"},
		{"fieldname": "fbp", "fieldtype": "Data", "label": "Meta Browser ID (fbp)"},
		{"fieldname": "first_touch_on", "fieldtype": "Datetime", "label": "First Touch On"},
		{"fieldname": "first_touch_source", "fieldtype": "Data", "label": "First Touch Source"},
		{"fieldname": "first_touch_medium", "fieldtype": "Data", "label": "First Touch Medium"},
		{"fieldname": "first_touch_campaign", "fieldtype": "Data", "label": "First Touch Campaign"},
		{"fieldname": "first_touch_landing_page", "fieldtype": "Small Text", "label": "First Touch Landing Page"},
	]
	return _chain(fields, insert_after)

def _chain(fields, insert_after):
	for field in fields:
		field["insert_after"] = insert_after
		insert_after = field["fieldname"]
	return fields

def get_custom_fields():
	from ob_revops.fields import collect

	fields = _core_fields()
	for doctype, extra in collect().items():
		fields.setdefault(doctype, []).extend(extra)
	return fields


def _core_fields():
	return {
		"CRM Lead": [
			*_attribution("lost_notes"),
			{
				"fieldname": "revisit_on",
				"fieldtype": "Date",
				"label": "Revisit On",
				"insert_after": "lead_temperature",
				"description": "When a Nurture lead comes back to the top of the list.",
			},
		],
		"CRM Deal": [
			*_attribution("lost_notes"),
			*_chain(
				[
					{"fieldname": "value_section", "fieldtype": "Section Break", "label": "Deal Value Split"},
					{"fieldname": "implementation_fee", "fieldtype": "Currency", "label": "Implementation Fee", "options": "currency"},
					{"fieldname": "hosting_mrr", "fieldtype": "Currency", "label": "Hosting MRR", "options": "currency"},
					{"fieldname": "support_amc", "fieldtype": "Currency", "label": "Support AMC (yearly)", "options": "currency"},
					{"fieldname": "value_col_1", "fieldtype": "Column Break"},
					{"fieldname": "follow_up_on", "fieldtype": "Date", "label": "Follow Up On"},
					{"fieldname": "competitor", "fieldtype": "Select", "label": "Lost To", "options": _select(COMPETITORS)},
				],
				"first_touch_landing_page",
			),
		],
		"CRM Lead Source": _chain(
			[
				{"fieldname": "channel_group", "fieldtype": "Select", "label": "Channel Group", "options": _select(CHANNEL_GROUPS), "in_list_view": 1},
				{"fieldname": "is_paid", "fieldtype": "Check", "label": "Paid Channel", "in_list_view": 1},
			],
			"source_name",
		),
		"UTM Campaign": _chain(
			[
				{"fieldname": "channel", "fieldtype": "Link", "label": "Channel", "options": "CRM Lead Source", "in_list_view": 1},
				{"fieldname": "start_date", "fieldtype": "Date", "label": "Start Date"},
				{"fieldname": "end_date", "fieldtype": "Date", "label": "End Date"},
				{"fieldname": "budget", "fieldtype": "Currency", "label": "Budget"},
			],
			"slug",
		),
		"OB Time Entry": _chain(
			[
				{"fieldname": "reference_doctype", "fieldtype": "Link", "label": "Reference Type", "options": "DocType", "read_only": 1},
				{"fieldname": "reference_name", "fieldtype": "Dynamic Link", "label": "Reference", "options": "reference_doctype", "read_only": 1},
			],
			"activity_type",
		),
		"FCRM Settings": _chain(
			[
				{"fieldname": "revops_tab", "fieldtype": "Tab Break", "label": "RevOps"},
				{"fieldname": "revops_rules_section", "fieldtype": "Section Break", "label": "Data Rules"},
				{"fieldname": "require_source", "fieldtype": "Check", "label": "Require a source on new leads and deals", "default": "1"},
				{"fieldname": "require_offer_for_inbound", "fieldtype": "Check", "label": "Require an offer for inbound leads", "default": "1"},
				{"fieldname": "require_icp_fit_to_qualify", "fieldtype": "Check", "label": "Require ICP fit before a lead is Qualified", "default": "1"},
				{"fieldname": "revops_rules_col", "fieldtype": "Column Break"},
				{"fieldname": "nurture_revisit_days", "fieldtype": "Int", "label": "Default revisit for Nurture leads (days)", "default": "30"},
				{"fieldname": "stalled_follow_up_days", "fieldtype": "Int", "label": "Default follow-up for Stalled deals (days)", "default": "14"},
				{"fieldname": "closing_window_days", "fieldtype": "Int", "label": "My Day: deals closing within (days)", "default": "14"},
				{"fieldname": "crm_activity_type", "fieldtype": "Link", "label": "My Day: activity type for CRM time", "options": "Activity Type"},
				{"fieldname": "icp_section", "fieldtype": "Section Break", "label": "ICP Fit Rules"},
				{
					"fieldname": "suggest_icp_fit",
					"fieldtype": "Check",
					"label": "Fill ICP fit from these rules when it is empty",
					"default": "1",
				},
				{
					"fieldname": "icp_rules",
					"fieldtype": "Table",
					"label": "ICP Rules",
					"options": "RevOps ICP Rule",
					"description": "Checked top to bottom; the first row whose filled-in conditions all match wins. Empty conditions match anything.",
				},
			],
			"persona_captured",
		),
	}

