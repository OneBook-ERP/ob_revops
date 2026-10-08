"""The three things OneBook sells, as ERPNext Items: named in Settings, made once if missing."""

import frappe

DEFAULT_ITEMS = {
	"implementation": ("item_implementation", "OneBook Implementation", "Nos"),
	"hosting": ("item_hosting", "OneBook Hosting (per month)", "Month"),
	"amc": ("item_amc", "OneBook Support AMC (per year)", "Year"),
}


def sales_items():
	settings = frappe.get_cached_doc("FCRM Settings")
	return {key: _ensure(settings.get(field), name, uom) for key, (field, name, uom) in DEFAULT_ITEMS.items()}


def _ensure(chosen, default_name, uom):
	if chosen and frappe.db.exists("Item", chosen):
		return chosen
	if not frappe.db.exists("Item", default_name):
		frappe.get_doc(
			doctype="Item",
			item_code=default_name,
			item_name=default_name,
			item_group=_service_group(),
			stock_uom=uom if frappe.db.exists("UOM", uom) else "Nos",
			is_stock_item=0,
			include_item_in_manufacturing=0,
			is_sales_item=1,
			is_purchase_item=0,
		).insert(ignore_permissions=True)
	return default_name


def _service_group():
	return frappe.db.get_value("Item Group", {"item_group_name": "Services"}) or frappe.db.get_value(
		"Item Group", {"is_group": 0}
	)
