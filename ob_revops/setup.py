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


MY_DAY_ACTIVITY_TYPE = "Sales"


def after_install():
	ensure_custom_fields()
	ensure_records()
	apply_model()
	seed_settings()
	ensure_layouts()
	ensure_activity_type()
	drop_retired_menu_items()


def after_migrate():
	ensure_custom_fields()
	ensure_records()
	ensure_layouts()
	ensure_activity_type()
	drop_retired_menu_items()


# An earlier build put My Day in CRM's user menu; it lives in the sidebar now.
RETIRED_MENU_ITEMS = ("ob_revops_my_day",)


def ensure_activity_type():
	"""CRM time goes on the timesheet under this activity type."""
	if not frappe.db.exists("Activity Type", MY_DAY_ACTIVITY_TYPE):
		frappe.get_doc({"doctype": "Activity Type", "activity_type": MY_DAY_ACTIVITY_TYPE}).insert(
			ignore_permissions=True
		)
	return MY_DAY_ACTIVITY_TYPE


def drop_retired_menu_items():
	# CRM's own menu sync only drops standard items, and the retired one was not standard.
	frappe.db.delete("CRM Dropdown Item", {"parenttype": "FCRM Settings", "name1": ["in", RETIRED_MENU_ITEMS]})


def ensure_custom_fields():
	fields = get_custom_fields()
	drop_shadowed_custom_fields(fields)
	create_custom_fields(fields, update=True)


def drop_shadowed_custom_fields(doctypes):
	"""Drop Custom Fields that a later release made standard on the same doctype.

	The doctype then holds the field twice and every Custom Field saved on it fails
	validation. Seen on Email Template: CRM's install added `reference_doctype`,
	which Frappe v16 now ships (frappe#39559), so installing ob_revops on a site
	whose CRM predates that broke. Only the duplicate definition goes; the column
	and its data stay, now described by the standard field.
	"""
	for doctype in doctypes:
		standard = set(frappe.get_all("DocField", filters={"parent": doctype}, pluck="fieldname"))
		shadowed = frappe.get_all(
			"Custom Field", filters={"dt": doctype, "fieldname": ["in", list(standard) or [""]]}, pluck="name"
		)
		if shadowed:
			frappe.db.delete("Custom Field", {"name": ["in", shadowed]})
			frappe.clear_cache(doctype=doctype)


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

# The Data tab shows every field it names, so it carries the full RevOps record.
DATA_SECTIONS = {
	"CRM Lead": [
		{
			"label": "Fit & Attribution",
			"name": "revops_section",
			"columns": [
				{"name": "revops_column", "fields": ["custom_lead_type", "icp_fit", "lead_temperature", "mql", "mql_on", "revisit_on"]},
				{"name": "revops_column_2", "fields": ["offer", "campaign", "heard_about_us", "referral_partner", "referred_by_customer", "partner_record"]},
			],
		},
		{
			"label": "Contact & Consent",
			"name": "revops_contact_section",
			"columns": [
				{"name": "revops_contact_column", "fields": ["contact_attempts", "last_attempt_on", "handoff_sla", "handoff_due_on", "handed_off_on"]},
				{"name": "revops_contact_column_2", "fields": ["marketing_consent", "consent_on", "consent_text", "import_batch", "platform_lead_id"]},
			],
		},
	],
	"CRM Deal": [
		{
			"label": "Deal Value",
			"name": "revops_value_section",
			"columns": [
				{"name": "revops_value_column", "fields": ["implementation_fee", "hosting_mrr", "support_amc"]},
				{"name": "revops_value_column_2", "fields": ["follow_up_on", "competitor", "mrr_at_win"]},
			],
		},
		{
			"label": "Fit & Attribution",
			"name": "revops_section",
			"columns": [
				{"name": "revops_column", "fields": ["icp_fit", "offer", "campaign", "heard_about_us", "marketing_consent"]},
				{"name": "revops_column_2", "fields": ["referral_partner", "referred_by_customer", "commission_rate", "commission_amount"]},
			],
		},
		{
			"label": "Win & Renewal",
			"name": "revops_win_section",
			"columns": [
				{"name": "revops_win_column", "fields": ["proposal_quotation", "discount_approval", "contract", "won_project", "expansion_of"]},
				{"name": "revops_win_column_2", "fields": ["hosting_start", "renewal_date", "churned", "churned_on", "churn_reason"]},
			],
		},
	],
}

TOUCH_SECTION = {
	"label": "First & Last Touch",
	"name": "revops_touch_section",
	"columns": [
		{"name": "revops_touch_column", "fields": ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "landing_page", "referrer"]},
		{
			"name": "revops_touch_column_2",
			"fields": ["first_touch_on", "first_touch_source", "first_touch_medium", "first_touch_campaign", "first_touch_landing_page", "gclid", "fbclid", "li_fat_id", "fbc", "fbp"],
		},
	],
}

# Fields added to a section after it was first placed: [(field, anchor it goes after)]
DATA_FIELDS = [("fbc", "li_fat_id"), ("fbp", "fbc")]

# layout -> [(field, anchor it goes after)]
QUICK_ENTRY_FIELDS = {"CRM Lead-Quick Entry": [("source", "lead_owner"), ("offer", "source")]}


def ensure_layouts():
	for doctype, sections in SIDE_PANEL_SECTIONS.items():
		layout = _load_layout(f"{doctype}-Side Panel")
		if layout is None:
			continue
		present = {section.get("name") for section in layout}
		missing = [section for section in sections if section["name"] not in present]
		if missing:
			_save_layout(f"{doctype}-Side Panel", layout + missing)

	for doctype, sections in DATA_SECTIONS.items():
		name = f"{doctype}-Data Fields"
		layout = _load_layout(name, tabbed=True)
		if layout is None:
			continue
		added = add_sections(layout, [*sections, TOUCH_SECTION])
		if add_fields(layout, DATA_FIELDS) or added:
			_save_layout(name, layout)

	for name, wanted in QUICK_ENTRY_FIELDS.items():
		layout = _load_layout(name, tabbed=True)
		if layout is not None and add_fields(layout, wanted):
			_save_layout(name, layout)


def add_sections(layout, sections):
	"""Append each missing section to the last tab, without fields the layout already
	shows; returns whether anything changed."""
	tab_sections = layout[-1]["sections"] if layout and "sections" in layout[-1] else layout
	present = {field for column in _columns(layout) for field in column.get("fields", [])}
	names = {section.get("name") for section in tab_sections}
	changed = False
	for section in sections:
		if section["name"] in names:
			continue
		columns = [{**column, "fields": [f for f in column["fields"] if f not in present]} for column in section["columns"]]
		if any(column["fields"] for column in columns):
			tab_sections.append({**section, "opened": True, "columns": columns})
			changed = True
	return changed


def add_fields(layout, wanted):
	"""Insert each missing field after its anchor; returns whether anything changed.
	A layout without the anchor is left alone rather than guessed at."""
	columns = _columns(layout)
	present = {field for column in columns for field in column.get("fields", [])}
	changed = False
	for fieldname, anchor in wanted:
		if fieldname in present:
			continue
		column = next((c for c in columns if anchor in c.get("fields", [])), None)
		if column is None:
			continue
		fields = column["fields"]
		fields.insert(fields.index(anchor) + 1, fieldname)
		present.add(fieldname)
		changed = True
	return changed


def _columns(layout):
	return [column for item in layout for section in item.get("sections", [item]) for column in section.get("columns", [])]


def _load_layout(name, tabbed=False):
	raw = frappe.db.get_value("CRM Fields Layout", name, "layout")
	if not raw:
		return None
	try:
		layout = json.loads(raw)
	except ValueError:
		return None
	# Side panels are flat; a tabbed one is not ours to restructure.
	if not isinstance(layout, list) or (not tabbed and any("sections" in item for item in layout)):
		return None
	return layout


def _save_layout(name, layout):
	frappe.db.set_value("CRM Fields Layout", name, "layout", json.dumps(layout))
