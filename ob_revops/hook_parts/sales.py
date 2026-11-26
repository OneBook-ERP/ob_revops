"""Hooks for the sales cycle: cadence, proposal approval, hand-off, renewals."""

doc_events = {
	"CRM Call Log": {"after_insert": "ob_revops.sales.cadence.on_call_log"},
	"CRM Task": {"on_update": "ob_revops.sales.cadence.on_task_update"},
	"CRM Deal": {
		"before_insert": "ob_revops.sales.partners.deal_before_insert",
		"validate": ["ob_revops.sales.proposal.guard_stage", "ob_revops.sales.handoff.before_save"],
		"on_update": "ob_revops.sales.handoff.after_save",
	},
	# A booking's My Day blocks move only with the booking (sales.bookings).
	"OB Time Entry": {
		"before_save": "ob_revops.sales.bookings.guard_block",
		"on_trash": "ob_revops.sales.bookings.guard_block",
	},
	"Quotation": {
		"on_update": "ob_revops.sales.proposal.on_quotation_change",
		"on_submit": "ob_revops.sales.proposal.on_quotation_change",
		"on_update_after_submit": "ob_revops.sales.proposal.on_quotation_change",
	},
}

scheduler_events = {
	"daily": ["ob_revops.sales.after_sale.book_renewal_tasks"],
	"cron": {"*/5 * * * *": ["ob_revops.sales.booking_mail.send_due_reminders"]},
}

after_migrate = "ob_revops.sales.setup.after_migrate"

# Reps see the bookings they attend; managers see all (sales.demos).
permission_query_conditions = {"Booking": "ob_revops.sales.demos.booking_query"}
has_permission = {"Booking": "ob_revops.sales.demos.booking_permission"}
