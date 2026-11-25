"""Hooks for task and project management: outcomes, reminders, routing, calendar."""

doc_events = {
	"CRM Task": {
		"validate": "ob_revops.tasks.outcomes.task_validate",
		"on_update": [
			"ob_revops.tasks.outcomes.task_on_update",
			"ob_revops.tasks.calendar.task_on_update",
		],
		"on_trash": "ob_revops.tasks.calendar.task_on_trash",
	},
	"Event": {"on_update": "ob_revops.tasks.calendar.event_on_update"},
	"CRM Call Log": {
		# on_update runs on insert too: a call logged by hand arrives already ended.
		"on_update": ["ob_revops.tasks.outcomes.call_log_on_update", "ob_revops.tasks.calls.call_log_on_update"],
	},
	"Task": {"before_insert": "ob_revops.tasks.marketing.task_before_insert"},
	"OB Time Entry": {"before_insert": "ob_revops.api.my_day.block_before_insert"},
}

# ob_projects' My Day lists CRM work waiting for a time through this hook.
ob_projects_day_sources = ["ob_revops.api.my_day.day_cards"]

after_install = "ob_revops.tasks.setup.after_migrate"
after_migrate = "ob_revops.tasks.setup.after_migrate"

scheduler_events = {
	"cron": {
		"*/15 * * * *": ["ob_revops.tasks.reminders.send_overdue_alerts"],
	},
	# The digest checks the configured hour itself, so the hour stays a setting.
	"hourly": ["ob_revops.tasks.reminders.send_morning_digest"],
}
