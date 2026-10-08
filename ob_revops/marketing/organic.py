"""Organic Metric Daily: one value per day, platform, entity and metric. Connectors
re-read recent days because platforms restate them, so writes are upserts."""

import frappe
from frappe.utils import cstr, flt, getdate


def upsert_metric(date, platform, entity_type, entity, metric, value):
	key = {
		"date": getdate(date),
		"platform": platform,
		"entity_type": cstr(entity_type),
		"entity": cstr(entity)[:140],
		"metric": metric,
	}
	existing = frappe.db.get_value("Organic Metric Daily", key)
	if existing:
		frappe.db.set_value("Organic Metric Daily", existing, "value", flt(value))
		return existing
	return frappe.get_doc({"doctype": "Organic Metric Daily", **key, "value": flt(value)}).insert(ignore_permissions=True).name


def upsert_many(platform, rows):
	"""rows: (date, entity_type, entity, {metric: value}). Returns how many values were written."""
	count = 0
	for date, entity_type, entity, metrics in rows:
		for metric, value in metrics.items():
			upsert_metric(date, platform, entity_type, entity, metric, value)
			count += 1
	return count
