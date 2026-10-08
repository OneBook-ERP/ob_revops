"""Hooks for task and project management: outcomes, reminders, routing, calendar."""

doc_events = {
	"CRM Task": {
		"validate": "ob_revops.tasks.outcomes.task_validate",
		"on_update": "ob_revops.tasks.outcomes.task_on_update",
	},
	"CRM Call Log": {"on_update": "ob_revops.tasks.outcomes.call_log_on_update"},
}
