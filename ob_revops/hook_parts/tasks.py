"""Hooks for task and project management: outcomes, reminders, routing, calendar."""

doc_events = {
	"CRM Task": {
		"validate": "ob_revops.tasks.outcomes.task_validate",
		"on_update": "ob_revops.tasks.outcomes.task_on_update",
	},
	"CRM Call Log": {"on_update": "ob_revops.tasks.outcomes.call_log_on_update"},
}

scheduler_events = {
	"cron": {
		"*/5 * * * *": ["ob_revops.tasks.speed_to_lead.alert_untouched_leads"],
		"*/15 * * * *": ["ob_revops.tasks.reminders.send_overdue_alerts"],
	},
	# The digest checks the configured hour itself, so the hour stays a setting.
	"hourly": ["ob_revops.tasks.reminders.send_morning_digest"],
}
