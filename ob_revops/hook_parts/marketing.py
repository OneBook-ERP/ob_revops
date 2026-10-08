"""Hooks of the marketing area (ROADMAP §1)."""

doc_events = {
	"CRM Lead": {
		"before_validate": "ob_revops.marketing.capture.fill_from_lead_form",
	},
	# frappe_whatsapp's doctype; the hook is inert on sites without that app.
	"WhatsApp Message": {
		"after_insert": "ob_revops.marketing.capture.whatsapp_message_after_insert",
	},
}
