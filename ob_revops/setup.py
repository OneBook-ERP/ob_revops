"""Install and migrate: fields, records and CRM layouts.

`apply_model` moves existing data onto the agreed model and runs once per site —
from the patch on sites that already had the app, and from `after_install` on
sites that get it fresh (Frappe marks every patch done on install, so the patch
alone would never run there). The rest is safe to repeat on every migrate.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint

from ob_revops import defaults
from ob_revops.custom_fields import get_custom_fields
from ob_revops.foundations import setup as foundations


MY_DAY_ACTIVITY_TYPE = "Sales"


def after_install():
	ensure_custom_fields()
	ensure_records()
	apply_model()
	seed_settings()
	ensure_layouts()
	ensure_activity_type()
	sync_crm_menu()
	foundations.run()


def after_migrate():
	ensure_custom_fields()
	ensure_records()
	ensure_layouts()
	ensure_activity_type()
	sync_crm_menu()
	foundations.run()


# An earlier build put My Day in CRM's user menu; it lives in the sidebar now.
RETIRED_MENU_ITEMS = ("ob_revops_my_day",)


def ensure_activity_type():
	"""CRM time goes on the timesheet under this activity type."""
	if not frappe.db.exists("Activity Type", MY_DAY_ACTIVITY_TYPE):
		frappe.get_doc({"doctype": "Activity Type", "activity_type": MY_DAY_ACTIVITY_TYPE}).insert(
			ignore_permissions=True
		)
	return MY_DAY_ACTIVITY_TYPE


def sync_crm_menu():
	# CRM only syncs its menu in its own after_migrate; a fresh install of this app
	# would otherwise wait for the next migrate to show "My Day".
	from crm.fcrm.doctype.fcrm_settings.fcrm_settings import sync_table

	sync_table("dropdown_items", "standard_dropdown_items")
	# CRM's sync only drops standard items, and the retired one was not standard.
	frappe.db.delete("CRM Dropdown Item", {"parenttype": "FCRM Settings", "name1": ["in", RETIRED_MENU_ITEMS]})


def ensure_custom_fields():
	create_custom_fields(get_custom_fields(), update=True)


def ensure_records():
	"""Create what the model needs and is missing. Never overwrites existing records,
	so changes made in the UI survive a migrate."""
	for name, status_type, color, position in defaults.LEAD_STATUSES:
		_insert_if_missing(
			"CRM Lead Status",
			name,
			{"lead_status": name, "type": status_type, "color": color, "position": position},
		)
	for name, status_type, probability, color, position in defaults.DEAL_STATUSES:
		_insert_if_missing(
			"CRM Deal Status",
			name,
			{
				"deal_status": name,
				"type": status_type,
				"probability": probability,
				"color": color,
				"position": position,
			},
		)
	for reason in (*defaults.LEAD_LOST_REASONS, *defaults.DEAL_LOST_REASONS, "Other"):
		_insert_if_missing("CRM Lost Reason", reason, {"lost_reason": reason})
	for name, group, is_paid in defaults.SOURCES:
		_insert_if_missing("CRM Lead Source", name, {"source_name": name})
		if not frappe.db.get_value("CRM Lead Source", name, "channel_group"):
			frappe.db.set_value("CRM Lead Source", name, {"channel_group": group, "is_paid": is_paid})
	for name, intent in defaults.OFFERS:
		_insert_if_missing("Lead Offer", name, {"offer_name": name, "intent": intent})


def _insert_if_missing(doctype, name, values):
	if frappe.db.exists(doctype, name):
		return
	frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


def apply_model():
	"""Rename or merge old statuses, sources and lost reasons onto the model, filling
	the fields each mapping implies, then put the model's records in order."""
	ensure_records()

	for old, new in defaults.LOST_REASON_MAP.items():
		_move("CRM Lost Reason", old, new)

	for old, (new, fills) in defaults.LEAD_STATUS_MAP.items():
		_fill("CRM Lead", {"status": old}, fills)
		_move("CRM Lead Status", old, new)

	for old, (new, fills) in defaults.DEAL_STATUS_MAP.items():
		_fill("CRM Deal", {"status": old}, fills)
		_move("CRM Deal Status", old, new)

	for old, (new, fills) in defaults.SOURCE_MAP.items():
		for doctype in ("CRM Lead", "CRM Deal"):
			_fill(doctype, {"source": old}, fills)
		_move("CRM Lead Source", old, new)

	# A record with no source at all is unknown, not missing: say so explicitly, so
	# the "source required" rule never trips over history.
	for doctype in ("CRM Lead", "CRM Deal"):
		table = frappe.qb.DocType(doctype)
		(
			frappe.qb.update(table)
			.set(table.source, "Unattributed")
			.where(table.source.isnull() | (table.source == ""))
			.run()
		)

	_order_statuses()


def _fill(doctype, where, fills):
	"""Set each field on the matching rows, only where it is still empty."""
	table = frappe.qb.DocType(doctype)
	for fieldname, value in fills.items():
		query = frappe.qb.update(table).set(table[fieldname], value)
		for key, match in where.items():
			query = query.where(table[key] == match)
		query.where(table[fieldname].isnull() | (table[fieldname] == "")).run()


def _move(doctype, old, new):
	"""Rename `old` to `new`, merging when `new` exists. Every Link to it follows."""
	if old == new or not frappe.db.exists(doctype, old):
		return
	if old.lower() == new.lower():
		# MariaDB compares names case-insensitively, so a case-only rename would
		# look like a merge into itself. Step through a temporary name.
		temp = f"{new} (renaming)"
		frappe.rename_doc(doctype, old, temp, force=True, show_alert=False)
		old = temp
	merge = bool(frappe.db.exists(doctype, new))
	frappe.rename_doc(doctype, old, new, force=True, merge=merge, show_alert=False)


def _order_statuses():
	"""Make the model's statuses carry the model's type, colour and order. Statuses
	outside the model keep theirs and sort after it."""
	for name, status_type, color, position in defaults.LEAD_STATUSES:
		frappe.db.set_value(
			"CRM Lead Status", name, {"type": status_type, "color": color, "position": position}
		)
	for name, status_type, probability, color, position in defaults.DEAL_STATUSES:
		frappe.db.set_value(
			"CRM Deal Status",
			name,
			{"type": status_type, "probability": probability, "color": color, "position": position},
		)
	_push_after("CRM Lead Status", [s[0] for s in defaults.LEAD_STATUSES])
	_push_after("CRM Deal Status", [s[0] for s in defaults.DEAL_STATUSES])


def _push_after(doctype, model_names):
	others = frappe.get_all(
		doctype, filters={"name": ["not in", model_names]}, pluck="name", order_by="position asc"
	)
	for offset, name in enumerate(others, start=len(model_names) + 1):
		frappe.db.set_value(doctype, name, "position", offset)


def seed_settings():
	"""Switch the rules on and seed the ICP table, once per site.

	Frappe does not apply a custom field's default to a single doctype that already
	has stored values, so without this every rule would start switched off.
	"""
	settings = frappe.get_single("FCRM Settings")
	for field in get_custom_fields()["FCRM Settings"]:
		if field.get("default") is None:
			continue
		value = field["default"]
		settings.set(field["fieldname"], cint(value) if field["fieldtype"] in ("Check", "Int") else value)
	settings.crm_activity_type = settings.crm_activity_type or ensure_activity_type()
	if not settings.get("icp_rules"):
		for rule in defaults.DEFAULT_ICP_RULES:
			if rule.get("industry") and not frappe.db.exists("CRM Industry", rule["industry"]):
				continue
			settings.append("icp_rules", rule)
	settings.save(ignore_permissions=True)


# CRM's own UI draws forms from CRM Fields Layout records, not from the doctype,
# so custom fields stay invisible there until a layout names them.
SIDE_PANEL_SECTIONS = {
	"CRM Lead": [
		{
			"label": "Fit & Attribution",
			"name": "revops_section",
			"opened": True,
			"columns": [
				{
					"name": "revops_column",
					"fields": ["icp_fit", "lead_temperature", "offer", "campaign", "revisit_on", "mql"],
				}
			],
		}
	],
	"CRM Deal": [
		{
			"label": "Deal Value",
			"name": "revops_value_section",
			"opened": True,
			"columns": [
				{
					"name": "revops_value_column",
					"fields": ["implementation_fee", "hosting_mrr", "support_amc", "follow_up_on"],
				}
			],
		},
		{
			"label": "Fit & Attribution",
			"name": "revops_section",
			"opened": True,
			"columns": [
				{
					"name": "revops_column",
					"fields": ["source", "offer", "campaign", "icp_fit", "competitor"],
				}
			],
		},
	],
}

QUICK_ENTRY_FIELDS = {"CRM Lead": ("lead_section", ["source", "offer"])}


def ensure_layouts():
	for doctype, sections in SIDE_PANEL_SECTIONS.items():
		layout = _load_layout(f"{doctype}-Side Panel")
		if layout is None:
			continue
		present = {section.get("name") for section in layout}
		missing = [section for section in sections if section["name"] not in present]
		if missing:
			_save_layout(f"{doctype}-Side Panel", layout + missing)

	for doctype, (section_name, fields) in QUICK_ENTRY_FIELDS.items():
		layout = _load_layout(f"{doctype}-Quick Entry")
		section = next((s for s in layout or [] if s.get("name") == section_name), None)
		if not section or not section.get("columns"):
			continue
		present = {field for column in section["columns"] for field in column.get("fields", [])}
		missing = [field for field in fields if field not in present]
		if missing:
			section["columns"][-1].setdefault("fields", []).extend(missing)
			_save_layout(f"{doctype}-Quick Entry", layout)


def _load_layout(name):
	raw = frappe.db.get_value("CRM Fields Layout", name, "layout")
	if not raw:
		return None
	try:
		layout = json.loads(raw)
	except ValueError:
		return None
	# Some layouts are tabs holding sections; only the flat form is extended here.
	if not isinstance(layout, list) or any("sections" in item for item in layout):
		return None
	return layout


def _save_layout(name, layout):
	frappe.db.set_value("CRM Fields Layout", name, "layout", json.dumps(layout))
