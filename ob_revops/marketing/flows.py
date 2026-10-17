"""Nurture as CRM Workflow Automations (Settings > Workflow Automations).

Each sequence is an Automation Flow on CRM Lead that starts when the lead moves to
Nurture: email from a CRM Email Template, wait for a reply ("The prospect
replied", raised for email by CRM and for WhatsApp by `onechat_bridge`), and only
if nobody replied and the lead is still in Nurture, the next touch. The flows are
made switched off and never overwritten: an admin reviews, edits in the builder
and enables them. The WhatsApp touch is a task for the owner until a Meta-approved
onechat template is picked for it in the builder.
"""

import json

import frappe

FLOW = "Automation Flow"
FRAPPE_MODULE = "Automation"
NURTURE = "Nurture"
WEBINAR_OFFER = "Webinar Registration"
REPLIED = "crm.prospect_message_received"
STILL_WAITING = "context['event'].get('outcome') == 'Timed Out' and doc.status == 'Nurture'"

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


def ensure_nurture_flows():
	# onechat ships a bot-flow doctype under the same name; where it won the sync,
	# Frappe's engine has no table of its own and there is nothing to seed into.
	if frappe.db.get_value("DocType", FLOW, "module") != FRAPPE_MODULE:
		return
	for name, subject, body in EMAIL_TEMPLATES:
		ensure_email_template(name, subject, body)
	for title, filters, steps in starter_flows():
		if not frappe.db.exists(FLOW, {"title": title}):
			make_flow(title, filters, steps)


def starter_flows():
	return [
		(
			"Nurture - default",
			[["offer", "!=", WEBINAR_OFFER]],
			[
				email("Nurture - Manufacturing case study"),
				wait_for_reply(days=7),
				{"step_type": "If", "step_condition": STILL_WAITING},
				{**whatsapp_task(), "parent_step": 3, "branch": "If"},
				{**wait_for_reply(days=14), "parent_step": 3, "branch": "If"},
				{"step_type": "If", "step_condition": STILL_WAITING, "parent_step": 3, "branch": "If"},
				{**email("Nurture - Check-in"), "parent_step": 6, "branch": "If"},
			],
		),
		(
			"Nurture - webinar follow-up",
			[["offer", "=", WEBINAR_OFFER]],
			[
				email("Webinar - Recording"),
				wait_for_reply(days=4),
				{"step_type": "If", "step_condition": STILL_WAITING},
				{**whatsapp_task(), "parent_step": 3, "branch": "If"},
			],
		),
	]


def email(template):
	return {
		"step_type": "Action",
		"action_type": "SendCRMEmail",
		"params": {"email_template": template},
		"step_condition": "doc.email",
	}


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


def whatsapp_task():
	return {
		"step_type": "Action",
		"action_type": "CreateDocument",
		"params": {
			"doctype": "CRM Task",
			"values": {
				"title": "WhatsApp follow-up: {{ doc.lead_name or doc.name }}",
				"description": "No reply to the nurture email. Send a WhatsApp check-in from the chat panel.",
				"reference_doctype": "CRM Lead",
				"reference_docname": "{{ doc.name }}",
				"assigned_to": "{{ doc.lead_owner or '' }}",
				"status": "Todo",
				"priority": "Medium",
				"task_type": "WhatsApp",
			},
		},
	}


def make_flow(title, filters, steps):
	flow = frappe.get_doc(
		{
			"doctype": FLOW,
			"title": title,
			"document_type": "CRM Lead",
			"enabled": 0,
			"trigger_type": "Field Value Changed",
			"trigger_field": "status",
			"to_value": NURTURE,
			"filters": json.dumps(filters),
			"actions": [
				{**step, "step_key": f"s{idx}", "params": json.dumps(step.get("params") or {})}
				for idx, step in enumerate(steps, start=1)
			],
		}
	)
	flow.insert(ignore_permissions=True)
	return flow.name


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
