"""Nurture sequences: timed emails and WhatsApp follow-ups for leads parked in a
stage (Nurture by default), stopped the moment the lead replies or moves on.

Emails go out through CRM's own Communication, so they show on the lead's
activity like any email a rep sends. WhatsApp follow-ups use frappe_whatsapp when
the site has it; otherwise they become a CRM task for the lead's owner with the
message and a wa.me link ready, because a WhatsApp nobody sends is worse than a
task someone ticks off.
"""

from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate, now_datetime, today

from ob_revops.marketing.touch import normalise_mobile

DEFAULT_COUNTRY_CODE = "91"


# --- enrolment ---------------------------------------------------------------


def lead_on_update(doc, method=None):
	if not doc.has_value_changed("status"):
		return
	stop(doc.name, _("Moved to {0}").format(doc.status), keep_status=doc.status)
	sequence = sequence_for(doc)
	if sequence:
		enroll(doc, sequence)


def sequence_for(lead):
	"""The enabled sequence for this stage: one for the lead's offer first, else one for any offer."""
	sequences = frappe.get_all(
		"Nurture Sequence",
		filters={"enabled": 1, "lead_status": lead.status},
		fields=["name", "offer"],
		order_by="creation asc",
	)
	return next((s.name for s in sequences if s.offer and s.offer == lead.get("offer")), None) or next(
		(s.name for s in sequences if not s.offer), None
	)


def enroll(lead, sequence):
	if frappe.db.exists("Nurture Enrollment", {"lead": lead.name, "status": "Active"}):
		return None
	steps = frappe.get_doc("Nurture Sequence", sequence).steps
	if not steps:
		return None
	started = now_datetime()
	return frappe.get_doc(
		{
			"doctype": "Nurture Enrollment",
			"lead": lead.name,
			"sequence": sequence,
			"status": "Active",
			"enrolled_on": started,
			"next_step": 0,
			"next_run_on": add_days(started, cint(steps[0].day)),
		}
	).insert(ignore_permissions=True)


def stop(lead, reason, keep_status=None):
	"""Stop the lead's active sequences, except one that belongs to `keep_status`."""
	for row in frappe.get_all("Nurture Enrollment", filters={"lead": lead, "status": "Active"}, fields=["name", "sequence"]):
		if keep_status and frappe.db.get_value("Nurture Sequence", row.sequence, "lead_status") == keep_status:
			continue
		frappe.db.set_value("Nurture Enrollment", row.name, {"status": "Stopped", "stopped_reason": reason[:140]})


def stop_on_email_reply(doc, method=None):
	if doc.get("reference_doctype") == "CRM Lead" and doc.get("sent_or_received") == "Received" and doc.get("reference_name"):
		stop(doc.reference_name, _("Replied by email"))


def stop_on_whatsapp_reply(doc, method=None):
	if doc.get("type") == "Incoming" and doc.get("reference_doctype") == "CRM Lead" and doc.get("reference_name"):
		stop(doc.reference_name, _("Replied on WhatsApp"))


# --- sending -----------------------------------------------------------------


def run_due(now=None):
	"""Hourly: send every step that has come due."""
	now = get_datetime(now) if now else now_datetime()
	for name in frappe.get_all(
		"Nurture Enrollment", filters={"status": "Active", "next_run_on": ["<=", now]}, pluck="name", limit=500
	):
		try:
			advance(name)
		except Exception:
			frappe.log_error(title=f"Nurture step failed for {name}")


def advance(name):
	enrollment = frappe.get_doc("Nurture Enrollment", name)
	steps = frappe.get_doc("Nurture Sequence", enrollment.sequence).steps
	index = cint(enrollment.next_step)
	if index < len(steps):
		lead = frappe.get_doc("CRM Lead", enrollment.lead)
		step = steps[index]
		if step.channel == "Email":
			send_email(lead, step.email_template)
		else:
			send_whatsapp(lead, step.whatsapp_template)
		index += 1
	if index >= len(steps):
		enrollment.update({"status": "Completed", "next_step": index, "next_run_on": None})
	else:
		enrollment.update({"next_step": index, "next_run_on": add_days(enrollment.enrolled_on, cint(steps[index].day))})
	enrollment.save(ignore_permissions=True)


def context(lead):
	owner = lead.get("lead_owner")
	return {
		**lead.as_dict(),
		"lead_owner_name": frappe.utils.get_fullname(owner) if owner else "OneBook",
	}


def send_email(lead, template_name):
	if not lead.email or not template_name:
		return None
	template = frappe.get_doc("Email Template", template_name)
	values = context(lead)
	body = template.response_html if template.get("use_html") else template.response
	from frappe.core.doctype.communication.email import make

	return make(
		doctype="CRM Lead",
		name=lead.name,
		subject=frappe.render_template(template.subject, values),
		content=frappe.render_template(body or "", values),
		recipients=lead.email,
		send_email=True,
		communication_medium="Email",
	)


def send_whatsapp(lead, template_name):
	mobile = normalise_mobile(lead.get("mobile_no") or lead.get("phone"))
	if not template_name or len(mobile) != 10:
		return None
	message = frappe.render_template(frappe.db.get_value("WhatsApp Follow-up Template", template_name, "message"), context(lead))
	number = DEFAULT_COUNTRY_CODE + mobile
	if frappe.db.exists("DocType", "WhatsApp Message"):
		return frappe.get_doc(
			{"doctype": "WhatsApp Message", "type": "Outgoing", "to": number, "message": message, "content_type": "text", "reference_doctype": "CRM Lead", "reference_name": lead.name}
		).insert(ignore_permissions=True)
	task = {
		"doctype": "CRM Task",
		"title": _("Send WhatsApp follow-up to {0}").format(lead.lead_name or lead.first_name),
		"description": f"<p>{frappe.utils.escape_html(message)}</p><p><a href=\"https://wa.me/{number}?text={quote(message)}\">https://wa.me/{number}</a></p>",
		"assigned_to": lead.lead_owner,
		"status": "Todo",
		"priority": "Medium",
		"due_date": f"{today()} 18:00:00",
		"reference_doctype": "CRM Lead",
		"reference_docname": lead.name,
	}
	if frappe.get_meta("CRM Task").has_field("task_type"):
		task["task_type"] = "WhatsApp"
	return frappe.get_doc(task).insert(ignore_permissions=True)


# --- templates ---------------------------------------------------------------


@frappe.whitelist()
def templates_for(lead):
	"""Email and WhatsApp templates that fit the lead's offer and stage, closest first."""
	doc = frappe.get_doc("CRM Lead", lead)
	doc.check_permission("read")

	def rank(row):
		return (row.get("offer") == doc.get("offer")) * 2 + (row.get("lead_status") == doc.status)

	def fits(row):
		return (not row.get("offer") or row.offer == doc.get("offer")) and (not row.get("lead_status") or row.lead_status == doc.status)

	email = frappe.get_all("Email Template", fields=["name", "subject", "offer", "lead_status"])
	whatsapp = frappe.get_all("WhatsApp Follow-up Template", fields=["name", "message", "offer", "lead_status"])
	return {
		"email": sorted((t for t in email if fits(t)), key=rank, reverse=True),
		"whatsapp": sorted((t for t in whatsapp if fits(t)), key=rank, reverse=True),
	}


# --- the Nurture page --------------------------------------------------------


@frappe.whitelist()
def get_setup():
	"""Sequences with their steps and enrolment counts, and the templates steps can use."""
	frappe.has_permission("Nurture Sequence", "read", throw=True)
	counts = {}
	for row in frappe.db.sql("select sequence, status, count(*) as n from `tabNurture Enrollment` group by sequence, status", as_dict=True):
		counts.setdefault(row.sequence, {})[row.status] = row.n
	sequences = []
	for name in frappe.get_all("Nurture Sequence", order_by="creation asc", pluck="name"):
		doc = frappe.get_doc("Nurture Sequence", name)
		sequences.append(
			{
				"name": doc.name,
				"sequence_name": doc.sequence_name,
				"enabled": doc.enabled,
				"lead_status": doc.lead_status,
				"offer": doc.offer,
				"steps": [{"day": s.day, "channel": s.channel, "email_template": s.email_template, "whatsapp_template": s.whatsapp_template} for s in doc.steps],
				"active": counts.get(name, {}).get("Active", 0),
				"completed": counts.get(name, {}).get("Completed", 0),
				"stopped": counts.get(name, {}).get("Stopped", 0),
			}
		)
	return {
		"sequences": sequences,
		"email_templates": frappe.get_all("Email Template", fields=["name", "subject", "offer", "lead_status"], order_by="name asc"),
		"whatsapp_templates": frappe.get_all("WhatsApp Follow-up Template", fields=["name", "message", "offer", "lead_status"], order_by="name asc"),
		"statuses": frappe.get_all("CRM Lead Status", pluck="name", order_by="position asc"),
		"offers": frappe.get_all("Lead Offer", filters={"disabled": 0}, pluck="name", order_by="name asc"),
	}


@frappe.whitelist(methods=["POST"])
def save_sequence(values, name=None):
	values = frappe.parse_json(values) if isinstance(values, str) else dict(values)
	doc = frappe.get_doc("Nurture Sequence", name) if name else frappe.new_doc("Nurture Sequence")
	if not name:
		doc.sequence_name = values.get("sequence_name")
	for field in ("enabled", "lead_status", "offer"):
		if field in values:
			doc.set(field, values[field] or (0 if field == "enabled" else None))
	if "steps" in values:
		doc.set("steps", [])
		for step in values["steps"] or []:
			doc.append("steps", {key: step.get(key) for key in ("day", "channel", "email_template", "whatsapp_template")})
	doc.save()
	return doc.name


@frappe.whitelist(methods=["POST"])
def save_email_template(values, name=None):
	"""CRM's own Email Template, tagged with the offer and stage it is written for."""
	values = frappe.parse_json(values) if isinstance(values, str) else dict(values)
	doc = frappe.get_doc("Email Template", name) if name else frappe.new_doc("Email Template")
	if not name:
		doc.name = values.get("name")
		doc.set("__newname", values.get("name"))
	for field in ("subject", "response", "offer", "lead_status"):
		if field in values:
			doc.set(field, values[field] or None)
	# CRM's template picker shows enabled templates for its doctype.
	doc.reference_doctype = "CRM Lead"
	if doc.meta.has_field("enabled") and not name:
		doc.enabled = 1
	doc.save()
	return doc.name


@frappe.whitelist(methods=["POST"])
def save_whatsapp_template(values, name=None):
	values = frappe.parse_json(values) if isinstance(values, str) else dict(values)
	doc = frappe.get_doc("WhatsApp Follow-up Template", name) if name else frappe.new_doc("WhatsApp Follow-up Template")
	if not name:
		doc.template_name = values.get("template_name")
	for field in ("message", "offer", "lead_status"):
		if field in values:
			doc.set(field, values[field] or None)
	doc.save()
	return doc.name
