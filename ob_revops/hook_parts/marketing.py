"""Hooks of the marketing area (ROADMAP §1)."""

doc_events = {
	"CRM Lead": {
		"before_validate": "ob_revops.marketing.capture.fill_from_lead_form",
		"after_insert": "ob_revops.marketing.connectors.apollo.enqueue_enrichment",
		"on_update": [
			"ob_revops.marketing.conversions.lead_on_update",
			"ob_revops.marketing.nurture.lead_on_update",
		],
	},
	"CRM Deal": {
		"after_insert": "ob_revops.marketing.conversions.deal_after_insert",
		"on_update": "ob_revops.marketing.conversions.deal_on_update",
	},
	# frappe_whatsapp's doctype; the hook is inert on sites without that app.
	"WhatsApp Message": {
		"after_insert": [
			"ob_revops.marketing.capture.whatsapp_message_after_insert",
			"ob_revops.marketing.nurture.stop_on_whatsapp_reply",
		],
	},
	"Communication": {
		"after_insert": "ob_revops.marketing.nurture.stop_on_email_reply",
	},
}

scheduler_events = {
	"daily": ["ob_revops.marketing.sync.run_daily"],
	"hourly": ["ob_revops.marketing.sync.run_hourly", "ob_revops.marketing.conversions.retry_pending", "ob_revops.marketing.nurture.run_due"],
}

after_install = "ob_revops.marketing.setup.after_migrate"
after_migrate = "ob_revops.marketing.setup.after_migrate"
