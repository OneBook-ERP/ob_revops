"""Fields the marketing area adds to other apps' doctypes.

Lead and Deal get consent and the platform lead id under identical names, so CRM's
lead -> deal conversion carries them across like the attribution fields.
"""

import frappe

CAMPAIGN_STATUSES = ["Planned", "Live", "Paused", "Done"]
CONTENT_CHANNELS = ["Blog", "YouTube", "Instagram", "LinkedIn", "Newsletter", "Webinar", "Other"]


def _chain(fields, insert_after):
	for field in fields:
		field["insert_after"] = insert_after
		insert_after = field["fieldname"]
	return fields


def _consent(insert_after):
	return _chain(
		[
			{"fieldname": "consent_section", "fieldtype": "Section Break", "label": "Consent", "collapsible": 1},
			{
				"fieldname": "marketing_consent",
				"fieldtype": "Check",
				"label": "Consented to Marketing Use",
				"description": "Ticked on the form that captured them (DPDP). Without it nothing about this person is sent to an ad platform.",
			},
			{"fieldname": "consent_on", "fieldtype": "Datetime", "label": "Consent Given On", "read_only": 1},
			{"fieldname": "consent_col", "fieldtype": "Column Break"},
			{"fieldname": "consent_text", "fieldtype": "Small Text", "label": "Consent Wording Shown", "read_only": 1},
			{
				"fieldname": "platform_lead_id",
				"fieldtype": "Data",
				"label": "Platform Lead ID",
				"read_only": 1,
				"description": "The lead's id on LinkedIn or Google Ads lead forms; stops a sync creating it twice.",
			},
			{"fieldname": "import_batch", "fieldtype": "Data", "label": "Import Batch", "read_only": 1},
		],
		insert_after,
	)


def get_custom_fields():
	return {
		"UTM Campaign": _chain(
			[
				{
					"fieldname": "campaign_status",
					"fieldtype": "Select",
					"label": "Status",
					"options": "\n".join(CAMPAIGN_STATUSES),
					"default": "Planned",
					"in_list_view": 1,
					"in_standard_filter": 1,
				},
				{"fieldname": "campaign_owner", "fieldtype": "Link", "label": "Owner", "options": "User"},
				{"fieldname": "offer", "fieldtype": "Link", "label": "Offer", "options": "Lead Offer"},
				{"fieldname": "landing_page", "fieldtype": "Data", "label": "Landing Page", "options": "URL"},
			],
			"budget",
		),
		"FCRM Settings": _chain(
			[
				{"fieldname": "capture_section", "fieldtype": "Section Break", "label": "Lead Capture"},
				{
					"fieldname": "consent_wording",
					"fieldtype": "Small Text",
					"label": "Consent wording on forms",
					"default": "I agree that OneBook may contact me about its services and use my details to measure its advertising, as described in the privacy notice.",
					"description": "Shown next to the consent box by the onebook.app snippet and stored on each lead that ticks it (DPDP).",
				},
			],
			"icp_rules",
		),
		"CRM Lead": [
			*_consent("first_touch_landing_page"),
			{
				"fieldname": "enriched_on",
				"fieldtype": "Datetime",
				"label": "Enriched From Apollo On",
				"read_only": 1,
				"insert_after": "import_batch",
			},
			{
				"fieldname": "capture_notes",
				"fieldtype": "Small Text",
				"label": "Notes From the Form",
				"description": "Filled on a CRM form (an event stall); saved as a note on the lead.",
				"insert_after": "enriched_on",
			},
		],
		"CRM Deal": _consent("competitor"),
		# CRM's Facebook sync knows the form, not our campaign; the form carries it.
		"Facebook Lead Form": _chain(
			[
				{"fieldname": "campaign", "fieldtype": "Link", "label": "Campaign", "options": "UTM Campaign"},
				{"fieldname": "offer", "fieldtype": "Link", "label": "Offer", "options": "Lead Offer"},
			],
			"form_name",
		),
		# CRM's forms (Settings > Forms) are Web Forms; ours say which campaign they serve.
		"Web Form": _chain(
			[
				{"fieldname": "revops_section", "fieldtype": "Section Break", "label": "RevOps"},
				{"fieldname": "revops_campaign", "fieldtype": "Link", "label": "Campaign", "options": "UTM Campaign"},
				{"fieldname": "revops_offer", "fieldtype": "Link", "label": "Offer", "options": "Lead Offer"},
			],
			"doc_type",
		),
		**_onechat_fields(),
		"Email Template": _chain(
			[
				{"fieldname": "offer", "fieldtype": "Link", "label": "Offer", "options": "Lead Offer"},
				{"fieldname": "lead_status", "fieldtype": "Link", "label": "Lead Stage", "options": "CRM Lead Status"},
			],
			"reference_doctype",
		),
		"Task": _chain(
			[
				{"fieldname": "content_section", "fieldtype": "Section Break", "label": "Content", "collapsible": 1},
				{
					"fieldname": "content_channel",
					"fieldtype": "Select",
					"label": "Content Channel",
					"options": "\n" + "\n".join(CONTENT_CHANNELS),
					"in_standard_filter": 1,
				},
				{"fieldname": "publish_date", "fieldtype": "Date", "label": "Publish Date"},
				{"fieldname": "content_col", "fieldtype": "Column Break"},
				{"fieldname": "content_url", "fieldtype": "Data", "label": "Published URL", "options": "URL"},
				{
					"fieldname": "content_utm",
					"fieldtype": "Data",
					"label": "UTM Content Tag",
					"description": "The utm_content value its links carry; leads arriving with it are credited to this piece.",
				},
			],
			"checklist_items",
		),
	}


def _onechat_fields():
	"""onechat's tracked chat links carry the campaign a WhatsApp chat came from."""
	if not frappe.db.exists("DocType", "OneChat Chat Link"):
		return {}
	return {
		"OneChat Chat Link": _chain(
			[
				{"fieldname": "campaign", "fieldtype": "Link", "label": "Campaign", "options": "UTM Campaign"},
				{"fieldname": "offer", "fieldtype": "Link", "label": "Offer", "options": "Lead Offer"},
			],
			"label",
		)
	}
