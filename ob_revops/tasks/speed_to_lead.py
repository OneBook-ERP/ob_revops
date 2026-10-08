"""Speed-to-lead: a new inbound lead nobody has touched after N minutes alerts its
owner and their manager, once."""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, escape_html, now_datetime

from ob_revops.tasks.notify import crm_link, notify
from ob_revops.tasks.settings import setting

NEW_STATUS = "New"
# Older leads are history, not a missed response; never alert about them.
LOOKBACK_HOURS = 24


def alert_untouched_leads(now=None):
	minutes = cint(setting("speed_to_lead_minutes"))
	if minutes <= 0:
		return
	now = now or now_datetime()
	leads = frappe.get_all(
		"CRM Lead",
		filters={
			"status": NEW_STATUS,
			"converted": 0,
			"speed_alerted_on": ["is", "not set"],
			"first_responded_on": ["is", "not set"],
			"creation": ["between", [add_to_date(now, hours=-LOOKBACK_HOURS), add_to_date(now, minutes=-minutes)]],
		},
		fields=["name", "lead_name", "organization", "lead_owner", "source", "creation"],
		limit=200,
	)
	inbound = set(frappe.get_all("CRM Lead Source", filters={"channel_group": ["like", "Inbound%"]}, pluck="name"))
	for lead in leads:
		if lead.source not in inbound or touched(lead.name):
			continue
		_alert(lead, minutes)
		frappe.db.set_value("CRM Lead", lead.name, "speed_alerted_on", now, update_modified=False)


def touched(lead):
	"""Any call, note, finished task or sent email counts as a first touch."""
	ref = {"reference_doctype": "CRM Lead", "reference_docname": lead}
	return bool(
		frappe.db.exists("CRM Call Log", ref)
		or frappe.db.exists("FCRM Note", ref)
		or frappe.db.exists("CRM Task", {**ref, "status": "Done"})
		or frappe.db.exists(
			"Communication",
			{"reference_doctype": "CRM Lead", "reference_name": lead, "sent_or_received": "Sent"},
		)
	)


def managers_of(user):
	"""The owner's manager in CRM's sales hierarchy, or every Sales Manager when there is none."""
	if user:
		node = frappe.db.get_value("CRM Sales Hierarchy", {"user": user}, "reports_to")
		boss = node and frappe.db.get_value("CRM Sales Hierarchy", node, "user")
		if boss:
			return [boss]
	managers = frappe.get_all("Has Role", filters={"role": "Sales Manager", "parenttype": "User"}, pluck="parent")
	return frappe.get_all(
		"User",
		filters={"name": ["in", managers or [""]], "enabled": 1, "user_type": "System User"},
		pluck="name",
	)


def _alert(lead, minutes):
	who = lead.lead_name or lead.organization or lead.name
	text = _("<b>{0}</b> ({1}) has waited {2} minutes without a first touch").format(
		escape_html(who), escape_html(lead.source or ""), minutes
	)
	body = f'<p>{text}.</p><p><a href="{crm_link("CRM Lead", lead.name)}">{_("Open the lead")}</a></p>'
	recipients = ({lead.lead_owner} | set(managers_of(lead.lead_owner))) - {None, "Administrator"}
	for user in recipients:
		notify(
			user,
			text,
			"CRM Lead",
			lead.name,
			kind="Automation",
			email_subject=_("New lead waiting: {0}").format(who),
			email_body=body,
		)
