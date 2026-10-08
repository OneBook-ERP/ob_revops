"""Fields the task area adds: CRM task type and outcome, call outcome, alert stamps,
Auto Repeat on ERPNext Task, and the task settings on FCRM Settings."""

from ob_revops.tasks.constants import CALL_OUTCOMES, DEFAULT_MEETING_NOTES, OUTCOMES, TASK_TYPES


def get_custom_fields():
	return {
		"CRM Task": [
			{
				"fieldname": "task_type",
				"fieldtype": "Select",
				"label": "Type",
				"options": _select(TASK_TYPES),
				"insert_after": "priority",
				"in_list_view": 1,
				"in_standard_filter": 1,
			},
			{
				"fieldname": "outcome",
				"fieldtype": "Select",
				"label": "Outcome",
				"options": _select(OUTCOMES),
				"insert_after": "status",
				"depends_on": "eval:doc.status=='Done'",
				"description": "How it went. Connected moves a new lead to Connected; No Answer and Call Back to Attempting Contact.",
			},
			{
				"fieldname": "overdue_alerted_on",
				"fieldtype": "Datetime",
				"label": "Overdue Alert Sent On",
				"insert_after": "reference_docname",
				"read_only": 1,
				"hidden": 1,
				"no_copy": 1,
			},
		],
		"CRM Call Log": [
			{
				"fieldname": "call_outcome",
				"fieldtype": "Select",
				"label": "Outcome",
				"options": _select(CALL_OUTCOMES),
				"insert_after": "status",
			},
		],
		"CRM Lead": [
			{
				"fieldname": "speed_alerted_on",
				"fieldtype": "Datetime",
				"label": "Speed-to-Lead Alert Sent On",
				"insert_after": "revisit_on",
				"read_only": 1,
				"hidden": 1,
				"no_copy": 1,
			},
		],
		# Frappe only offers Auto Repeat on a doctype that has this field.
		"Task": [
			{
				"fieldname": "auto_repeat",
				"fieldtype": "Link",
				"label": "Auto Repeat",
				"options": "Auto Repeat",
				"insert_after": "checklist_items",
				"read_only": 1,
				"no_copy": 1,
			},
		],
		"FCRM Settings": _chain(
			[
				{"fieldname": "tasks_section", "fieldtype": "Section Break", "label": "Tasks and Reminders"},
				{
					"fieldname": "send_morning_digest",
					"fieldtype": "Check",
					"label": "Email each person a morning digest of their day",
					"default": "1",
				},
				{"fieldname": "digest_hour", "fieldtype": "Int", "label": "Digest hour (0-23, site time)", "default": "8"},
				{
					"fieldname": "send_overdue_alerts",
					"fieldtype": "Check",
					"label": "Alert the assignee when a CRM task goes overdue",
					"default": "1",
				},
				{"fieldname": "tasks_col", "fieldtype": "Column Break"},
				{
					"fieldname": "speed_to_lead_minutes",
					"fieldtype": "Int",
					"label": "Speed-to-lead: alert when a new inbound lead is untouched after (minutes)",
					"default": "15",
					"description": "0 switches the alert off. The owner and their manager are told.",
				},
				{"fieldname": "stalled_after_days", "fieldtype": "Int", "label": "Manager queue: open deal stalled after (days without change)", "default": "14"},
				{"fieldname": "meeting_minutes", "fieldtype": "Int", "label": "Meetings and demos last (minutes)", "default": "30"},
				{
					"fieldname": "meeting_notes_template",
					"fieldtype": "Text Editor",
					"label": "Meeting notes template",
					"default": DEFAULT_MEETING_NOTES,
					"description": "Put on the lead or deal as a note when a meeting or demo is marked done.",
				},
			],
			"icp_rules",
		),
	}


def _select(options):
	return "\n" + "\n".join(options)


def _chain(fields, insert_after):
	for field in fields:
		field["insert_after"] = insert_after
		insert_after = field["fieldname"]
	return fields
