"""Marketing's part of migrate: put its fields on CRM's forms.

CRM's /crm draws forms from CRM Fields Layout records, not the doctype, so
"How they heard about us" and the consent box stay invisible until a layout names
them. Each field goes in after an anchor field already on the layout; a layout
without the anchor is left alone rather than guessed at.
"""

import json

import frappe

# layout -> [(field, anchor it goes after)]
LAYOUT_FIELDS = {
	"CRM Lead-Side Panel": [("heard_about_us", "campaign"), ("marketing_consent", "heard_about_us")],
	"CRM Deal-Side Panel": [("heard_about_us", "campaign"), ("marketing_consent", "heard_about_us")],
	"CRM Lead-Quick Entry": [("heard_about_us", "offer"), ("marketing_consent", "heard_about_us")],
}


def after_migrate():
	ensure_layouts()


def ensure_layouts():
	for name, wanted in LAYOUT_FIELDS.items():
		raw = frappe.db.get_value("CRM Fields Layout", name, "layout")
		if not raw:
			continue
		try:
			layout = json.loads(raw)
		except ValueError:
			continue
		if add_fields(layout, wanted):
			frappe.db.set_value("CRM Fields Layout", name, "layout", json.dumps(layout))


def add_fields(layout, wanted):
	"""Insert each missing field after its anchor; returns whether anything changed."""
	columns = [
		column
		for item in layout
		for section in item.get("sections", [item])
		for column in section.get("columns", [])
	]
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
