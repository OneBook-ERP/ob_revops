"""Hooks of the marketing area (ROADMAP §1)."""

doc_events = {
	"CRM Lead": {
		"before_insert": [
			"ob_revops.marketing.web_forms.lead_before_insert",
			"ob_revops.marketing.onechat_bridge.lead_before_insert",
		],
		"before_validate": "ob_revops.marketing.capture.fill_from_lead_form",
		"after_insert": [
			"ob_revops.marketing.web_forms.lead_after_insert",
			"ob_revops.marketing.connectors.apollo.enqueue_enrichment",
		],
		"on_update": "ob_revops.marketing.conversions.lead_on_update",
	},
	"CRM Deal": {
		"after_insert": "ob_revops.marketing.conversions.deal_after_insert",
		"on_update": "ob_revops.marketing.conversions.deal_on_update",
	},
	# onechat's doctype; the hook is inert on sites without that app.
	"OneChat Message": {"on_update": "ob_revops.marketing.onechat_bridge.message_on_update"},
}

scheduler_events = {
	"daily": ["ob_revops.marketing.sync.run_daily"],
	"hourly": ["ob_revops.marketing.sync.run_hourly", "ob_revops.marketing.conversions.retry_pending"],
}

# CRM's Activity feed with WhatsApp bursts added (marketing.whatsapp_activity).
override_whitelisted_methods = {
	"crm.api.activities.get_activities": "ob_revops.marketing.whatsapp_activity.get_activities",
}

after_install = "ob_revops.marketing.setup.after_migrate"
after_migrate = "ob_revops.marketing.setup.after_migrate"
