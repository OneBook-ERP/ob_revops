"""Lead routing: new leads round-robin by source and territory.

Built on Frappe's own Assignment Rule, which CRM already edits in its Settings
(Assignment Rules) and which runs on every new lead: the rule assigns a ToDo,
and CRM turns the ToDo into `lead_owner`. A lead someone already owns has an
assignment, so rules only ever route leads that arrived without an owner — web
forms, syncs and imports. The condition is written in CRM's rule-builder shape
(`assign_condition_json`) so the rule stays editable there.

Helpdesk overrides the Assignment Rule class on this bench; its override only
changes who is picked for HD agents and falls back to Frappe's round robin.
"""

import json

import frappe
from frappe import _

DEFAULT_RULE = "New inbound leads – round robin"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MANAGER_ROLES = ("Sales Manager", "System Manager")


@frappe.whitelist(methods=["POST"])
def set_round_robin(name, users, sources=None, territories=None, priority=0, enabled=1):
	if not set(MANAGER_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only sales managers set lead routing."), frappe.PermissionError)
	users = frappe.parse_json(users) if isinstance(users, str) else users
	python, conditions = lead_condition(_list(sources), _list(territories))
	rule = (
		frappe.get_doc("Assignment Rule", name)
		if frappe.db.exists("Assignment Rule", name)
		else frappe.get_doc({"doctype": "Assignment Rule", "__newname": name, "document_type": "CRM Lead"})
	)
	rule.update(
		{
			"rule": "Round Robin",
			"priority": int(priority or 0),
			"disabled": 0 if int(enabled) else 1,
			"description": _("New lead for you: {{ lead_name or name }}"),
			"assign_condition": python or "True",
			"users": [{"user": user} for user in users],
		}
	)
	_set_condition_json(rule, conditions)
	if not rule.get("assignment_days"):
		rule.set("assignment_days", [{"day": day} for day in DAYS])
	if rule.is_new():
		rule.insert(ignore_permissions=True)
	else:
		rule.save(ignore_permissions=True)
	return rule.name


def lead_condition(sources=None, territories=None):
	"""The Python condition and CRM's JSON form of the same filter."""
	parts, conditions = [], []
	if sources:
		parts.append(f"(source and source in [{_quoted(sources)}])")
		conditions.append(["source", "in", list(sources)])
	if territories:
		if len(territories) == 1:
			parts.append(f"territory == {json.dumps(territories[0])}")
			conditions.append(["territory", "==", territories[0]])
		else:
			parts.append(f"(territory and territory in [{_quoted(territories)}])")
			conditions.append(["territory", "in", list(territories)])
	python = " and ".join(parts)
	joined = []
	for condition in conditions:
		if joined:
			joined.append("and")
		joined.append(condition)
	return python, joined


def ensure_default_rules():
	"""A switched-off rule for inbound leads, so turning routing on is: add reps, enable."""
	if frappe.db.exists("Assignment Rule", DEFAULT_RULE):
		return
	sources = frappe.get_all("CRM Lead Source", filters={"channel_group": ["like", "Inbound%"]}, pluck="name", order_by="name asc")
	if not sources:
		return
	python, conditions = lead_condition(sources)
	rule = frappe.get_doc(
		{
			"doctype": "Assignment Rule",
			"__newname": DEFAULT_RULE,
			"document_type": "CRM Lead",
			"rule": "Round Robin",
			"disabled": 1,
			"priority": 0,
			"description": _("New lead for you: {{ lead_name or name }}"),
			"assign_condition": python,
			"assignment_days": [{"day": day} for day in DAYS],
		}
	)
	_set_condition_json(rule, conditions)
	rule.insert(ignore_permissions=True)


def _set_condition_json(rule, conditions):
	# CRM adds this field to Assignment Rule; without CRM the Python condition is enough.
	if rule.meta.has_field("assign_condition_json"):
		rule.assign_condition_json = json.dumps(conditions)


def _list(value):
	if not value:
		return []
	if isinstance(value, str):
		value = frappe.parse_json(value) if value.startswith("[") else [value]
	return [item for item in value if item]


def _quoted(values):
	return ", ".join(json.dumps(value) for value in values)
