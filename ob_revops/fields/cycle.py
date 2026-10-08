"""Fields the marketing cycle adds: campaign plan, MQL hand-off, cycle settings."""

from ob_revops.cycle.launch import DEFAULT_LAUNCH_CHECKLIST


def get_custom_fields():
	return {
		"UTM Campaign": _chain(
			[
				{"fieldname": "plan_section", "fieldtype": "Section Break", "label": "Plan"},
				{"fieldname": "brief", "fieldtype": "Text Editor", "label": "Brief"},
				{"fieldname": "audience", "fieldtype": "Small Text", "label": "Audience"},
				{"fieldname": "plan_col", "fieldtype": "Column Break"},
				{"fieldname": "target_leads", "fieldtype": "Int", "label": "Target Leads"},
				{"fieldname": "target_mqls", "fieldtype": "Int", "label": "Target MQLs"},
				{"fieldname": "target_cpl", "fieldtype": "Currency", "label": "Target Cost per Lead"},
			],
			"budget",
		),
		"CRM Lead": _chain(
			[
				{
					"fieldname": "handoff_due_on",
					"fieldtype": "Datetime",
					"label": "Hand-off Due By",
					"read_only": 1,
					"description": "When the lead became MQL plus the hand-off SLA.",
				},
				{"fieldname": "handed_off_on", "fieldtype": "Datetime", "label": "Handed Off On", "read_only": 1},
				{"fieldname": "handoff_contacted_on", "fieldtype": "Datetime", "label": "Contacted After MQL On", "read_only": 1},
				{
					"fieldname": "handoff_sla",
					"fieldtype": "Select",
					"label": "Hand-off SLA",
					"options": "\nPending\nMet\nBreached",
					"read_only": 1,
				},
			],
			"mql_on",
		),
		"FCRM Settings": _chain(
			[
				{"fieldname": "cycle_section", "fieldtype": "Section Break", "label": "Marketing Cycle"},
				{
					"fieldname": "handoff_sla_hours",
					"fieldtype": "Int",
					"label": "MQL hand-off: owned and contacted within (hours)",
					"default": "24",
				},
				{
					"fieldname": "handoff_manager",
					"fieldtype": "Link",
					"label": "MQL hand-off: escalate breaches to",
					"options": "User",
					"description": "Empty: every enabled Sales Manager.",
				},
				{
					"fieldname": "reengage_after_days",
					"fieldtype": "Int",
					"label": "Flag open leads untouched for (days)",
					"default": "14",
				},
				{"fieldname": "cycle_col", "fieldtype": "Column Break"},
				{
					"fieldname": "pacing_tolerance_pct",
					"fieldtype": "Percent",
					"label": "Budget pacing: alert when off pace by more than (%)",
					"default": "20",
				},
				{
					"fieldname": "marketing_project",
					"fieldtype": "Link",
					"label": "Launch checklist project",
					"options": "Project",
					"description": "Empty: an internal project called “Marketing – Paid”, made on first launch.",
				},
				{
					"fieldname": "launch_checklist",
					"fieldtype": "Small Text",
					"label": "Launch checklist (one task per line)",
					"default": "\n".join(DEFAULT_LAUNCH_CHECKLIST),
				},
			],
			"icp_rules",
		),
	}


def _chain(fields, insert_after):
	for field in fields:
		field["insert_after"] = insert_after
		insert_after = field["fieldname"]
	return fields
