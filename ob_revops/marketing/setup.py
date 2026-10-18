"""Marketing's part of migrate: put its fields on CRM's forms.

CRM's /crm draws forms from CRM Fields Layout records, not the doctype, so
"How they heard about us" and the consent box stay invisible until a layout names
them. Each field goes in after an anchor field already on the layout; a layout
without the anchor is left alone rather than guessed at.
"""

import json

import frappe

from ob_revops.setup import add_fields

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
