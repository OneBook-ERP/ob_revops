"""Starter CRM Workflow Automations (Settings > Workflow Automations).

Follow-ups that are "when X happens, after a while, if still Y, do Z" live as
Automation Flows, editable in CRM's builder, instead of scheduler code:

- Nurture (default, webinar): email, wait for a reply ("The prospect replied",
  raised for email by CRM and for WhatsApp by `marketing.onechat_bridge`), and
  only if nobody replied and the lead is still in Nurture, the next touch.
  Made switched off: they email customers, so an admin reviews them first.
- Speed to lead, win-back, overdue Nurture revisit: internal tasks and alerts,
  made switched on. They run as Administrator, because a website or form lead is
  created by Guest, who can create neither tasks nor notifications.

Flows are made only when missing (by title) and never overwritten, so edits in
the builder survive migrate. What stays in code, and why, is in CLAUDE.md.
"""

import json

import frappe

FLOW = "Automation Flow"
# onechat used to ship a bot-flow doctype under the same name; where it still owns
# the name, Frappe's engine has no table of its own and there is nothing to seed.
FRAPPE_MODULE = "Automation"
NURTURE = "Nurture"
WEBINAR_OFFER = "Webinar Registration"
REPLIED = "crm.prospect_message_received"
STILL_WAITING = "context['event'].get('outcome') == 'Timed Out' and doc.status == 'Nurture'"
SPEED_TO_LEAD_MINUTES = 15
WINBACK_DAYS = 90
# Conditions see only the record, not the database: CRM stamps first_responded_on
# on the first email sent, sales.cadence stamps last_attempt_on on any call attempt.
UNTOUCHED = "doc.status == 'New' and not doc.converted and not doc.first_responded_on and not doc.last_attempt_on"

# (name, subject, body) — CRM Email Templates render against `doc`.
EMAIL_TEMPLATES = [
	(
		"Nurture - Manufacturing case study",
		"How a Coimbatore mill closed its books in 3 days",
		"<p>Hi {{ doc.first_name }},</p><p>You mentioned month-end takes too long. Here is how a textile "
		"mill moved from Tally and Excel to ERPNext and closed in 3 days.</p>"
		"<p>Worth a 20-minute look? Reply and we'll set it up.</p><p>The OneBook team</p>",
	),
	(
		"Nurture - Check-in",
		"Still looking at ERP this quarter?",
		"<p>Hi {{ doc.first_name }},</p><p>Checking in: is replacing Tally still on the plan this quarter? "
		"If the timing moved, tell us when to come back.</p><p>The OneBook team</p>",
	),
	(
		"Webinar - Recording",
		"The GST e-invoicing webinar recording",
		"<p>Hi {{ doc.first_name }},</p><p>Thanks for registering. The recording and the e-invoicing "
		"checklist are here: https://onebook.app/webinars/gst-e-invoicing</p><p>The OneBook team</p>",
	),
]


def ensure_starter_flows():
	if frappe.db.get_value("DocType", FLOW, "module") != FRAPPE_MODULE:
		return
	for name, subject, body in EMAIL_TEMPLATES:
		ensure_email_template(name, subject, body)
	for flow in starter_flows():
		if not frappe.db.exists(FLOW, {"title": flow["title"]}):
			make_flow(flow)


def starter_flows():
	return [*nurture_flows(), speed_to_lead_flow(), winback_flow(), overdue_revisit_flow()]


def nurture_flows():
	nurture = {
		"document_type": "CRM Lead",
		"enabled": 0,
		"trigger_type": "Field Value Changed",
		"trigger_field": "status",
		"to_value": NURTURE,
	}
	return [
		{
			**nurture,
			"title": "Nurture - default",
			"filters": [["offer", "!=", WEBINAR_OFFER]],
			"steps": [
				email("Nurture - Manufacturing case study"),
				wait_for_reply(days=7),
				{"step_type": "If", "step_condition": STILL_WAITING},
				{**whatsapp_task(), "parent_step": 3, "branch": "If"},
				{**wait_for_reply(days=14), "parent_step": 3, "branch": "If"},
				{"step_type": "If", "step_condition": STILL_WAITING, "parent_step": 3, "branch": "If"},
				{**email("Nurture - Check-in"), "parent_step": 6, "branch": "If"},
			],
		},
		{
			**nurture,
			"title": "Nurture - webinar follow-up",
			"filters": [["offer", "=", WEBINAR_OFFER]],
			"steps": [
				email("Webinar - Recording"),
				wait_for_reply(days=4),
				{"step_type": "If", "step_condition": STILL_WAITING},
				{**whatsapp_task(), "parent_step": 3, "branch": "If"},
			],
		},
	]


def speed_to_lead_flow():
	"""An inbound lead nobody has touched after 15 minutes alerts its owner and the
	Sales Managers. The inbound sources and the managers are the ones of the day the
	flow was made; both are plain lists to edit in the builder."""
	recipients = ["@assignees", *sales_managers()]
	text = f"{{{{ doc.lead_name or doc.name }}}} has waited {SPEED_TO_LEAD_MINUTES} minutes without a first touch"
	return {
		**internal("CRM Lead"),
		"title": "Speed to lead",
		"trigger_type": "Doc Created",
		"filters": [["source", "in", inbound_sources()]],
		"steps": [
			{"step_type": "Wait", "params": {"value": SPEED_TO_LEAD_MINUTES, "unit": "Minutes"}},
			{"step_type": "If", "step_condition": UNTOUCHED},
			{
				**action("SendCRMNotification", recipients=recipients, notification_text=text),
				"parent_step": 2,
				"branch": "If",
			},
			{
				**action(
					"SendNotification",
					channel="Email",
					recipients=recipients,
					subject="New lead waiting: {{ doc.lead_name or doc.name }}",
					message=f"<p>{text}.</p><p>Source: {{{{ doc.source or 'unknown' }}}}</p>",
				),
				"parent_step": 2,
				"branch": "If",
			},
		],
	}


def winback_flow():
	"""A lost deal books a win-back task for its owner, and links it on the deal."""
	return {
		**internal("CRM Deal"),
		"title": "Win back lost deals",
		"trigger_type": "Field Value Changed",
		"trigger_field": "status",
		"to_value": "Lost",
		"condition": "not doc.winback_task",
		"steps": [
			task(
				"CRM Deal",
				title="Win back {{ doc.organization or doc.name }}",
				description="Lost: {{ doc.lost_reason or 'no reason given' }}. Check whether things have changed.",
				assigned_to="{{ doc.deal_owner or '' }}",
				due_date=f"{{{{ frappe.utils.add_days(frappe.utils.today(), {WINBACK_DAYS}) }}}} 10:00:00",
				status="Backlog",
				task_type="Follow-up",
			),
			action(
				"SetFieldValue",
				field="winback_task",
				value="{{ context.steps.s1.destination_reference.name }}",
			),
		],
	}


def overdue_revisit_flow():
	"""The day after a Nurture lead's revisit date, if it is still in Nurture, tell its owner."""
	return {
		**internal("CRM Lead"),
		"title": "Overdue Nurture revisit",
		"trigger_type": "Date Based",
		"date_field": "revisit_on",
		"date_offset": 1,
		"date_direction": "After",
		"condition": f"doc.status == '{NURTURE}'",
		"steps": [
			action(
				"SendCRMNotification",
				recipients=["@assignees"],
				notification_text="Nurture lead {{ doc.lead_name or doc.name }} was due back on {{ doc.revisit_on }}",
			)
		],
	}


def internal(doctype):
	return {
		"document_type": doctype,
		"enabled": 1,
		"run_as": "Automation User",
		"automation_user": "Administrator",
	}


def action(action_type, **params):
	return {"step_type": "Action", "action_type": action_type, "params": params}


def email(template):
	return {**action("SendCRMEmail", email_template=template), "step_condition": "doc.email"}


def wait_for_reply(days):
	return {
		"step_type": "WaitForEvent",
		"params": {
			"event_name": REPLIED,
			"correlation_key": "CRM Lead:{{ doc.name }}",
			"timeout_value": days,
			"timeout_unit": "Days",
		},
	}


def task(reference_doctype, **values):
	values = {
		"reference_doctype": reference_doctype,
		"reference_docname": "{{ doc.name }}",
		"priority": "Medium",
		**values,
	}
	return action("CreateDocument", doctype="CRM Task", values=values)


def whatsapp_task():
	"""A task for the owner until a Meta-approved onechat template is picked in the builder."""
	return task(
		"CRM Lead",
		title="WhatsApp follow-up: {{ doc.lead_name or doc.name }}",
		description="No reply to the nurture email. Send a WhatsApp check-in from the chat panel.",
		assigned_to="{{ doc.lead_owner or '' }}",
		status="Todo",
		task_type="WhatsApp",
	)


def inbound_sources():
	return frappe.get_all(
		"CRM Lead Source", filters={"channel_group": ["like", "Inbound%"]}, pluck="name", order_by="name asc"
	)


def sales_managers():
	users = frappe.get_all(
		"Has Role", filters={"role": "Sales Manager", "parenttype": "User"}, pluck="parent"
	)
	enabled = frappe.get_all(
		"User",
		filters={"name": ["in", users or [""]], "enabled": 1, "user_type": "System User"},
		pluck="name",
		order_by="name asc",
	)
	return [user for user in enabled if user != "Administrator"]


def make_flow(flow):
	values = {key: value for key, value in flow.items() if key not in ("steps", "filters")}
	doc = frappe.get_doc(
		{
			"doctype": FLOW,
			**values,
			"filters": json.dumps(flow.get("filters") or []),
			"actions": [
				{**step, "step_key": f"s{idx}", "params": json.dumps(step.get("params") or {})}
				for idx, step in enumerate(flow["steps"], start=1)
			],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def ensure_email_template(name, subject, body):
	if frappe.db.exists("Email Template", name):
		return
	doc = frappe.get_doc(
		{
			"doctype": "Email Template",
			"__newname": name,
			"name": name,
			"subject": subject,
			"use_html": 1,
			"response_html": body,
			"response": body,
			"reference_doctype": "CRM Lead",
			"lead_status": NURTURE,
		}
	)
	if doc.meta.has_field("enabled"):
		doc.enabled = 1
	doc.insert(ignore_permissions=True)
