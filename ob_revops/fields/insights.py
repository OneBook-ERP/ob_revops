"""Settings the Insights dashboards read: the unit-economics assumptions."""


def get_custom_fields():
	fields = [
		{"fieldname": "insights_section", "fieldtype": "Section Break", "label": "Insights: Unit Economics"},
		{
			"fieldname": "insights_tools_cost_monthly",
			"fieldtype": "Currency",
			"label": "Sales & marketing tools cost per month (INR)",
			"description": "CRM, Apollo, ad tools and the like. Added to blended CAC.",
		},
		{
			"fieldname": "insights_monthly_churn",
			"fieldtype": "Percent",
			"label": "Monthly hosting churn (%)",
			"description": "For LTV. Empty means 2%.",
		},
		{
			"fieldname": "insights_gross_margin",
			"fieldtype": "Percent",
			"label": "Gross margin on hosting (%)",
			"description": "For LTV and CAC payback. Empty means 70%.",
		},
		{"fieldname": "insights_col", "fieldtype": "Column Break"},
		{
			"fieldname": "insights_activity_types",
			"fieldtype": "Small Text",
			"label": "Activity types counted as sales & marketing time",
			"description": "One per line. Submitted timesheet hours of these types (plus the My Day CRM type) are the team cost in blended CAC.",
		},
	]
	insert_after = "icp_rules"
	for field in fields:
		field["insert_after"] = insert_after
		insert_after = field["fieldname"]
	return {"FCRM Settings": fields}
