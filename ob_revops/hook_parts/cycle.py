doc_events = {
	"CRM Lead": {
		# After core's validate, so the MQL stamp is already on the document.
		"validate": "ob_revops.cycle.handoff.lead_validate",
	},
	"UTM Campaign": {
		"before_insert": "ob_revops.cycle.plan.fill_brief_template",
		"on_update": "ob_revops.cycle.launch.on_campaign_update",
	},
}

scheduler_events = {
	"hourly": ["ob_revops.cycle.handoff.check_handoff_slas"],
	"daily": [
		"ob_revops.cycle.nurture.flag_untouched_leads",
		"ob_revops.cycle.nurture.flag_overdue_nurture",
		"ob_revops.cycle.plan.alert_campaigns",
	],
}
