doc_events = {
	"CRM Lead": {
		"before_validate": "ob_revops.rules.lead_before_validate",
		"validate": "ob_revops.rules.lead_validate",
	},
	"CRM Deal": {
		"before_validate": "ob_revops.rules.deal_before_validate",
		"validate": "ob_revops.rules.deal_validate",
	},
}
