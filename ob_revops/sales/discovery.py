"""Discovery notes on a deal: one Deal Discovery record per deal."""

import frappe

from ob_revops.sales.stages import advance_to

EDITABLE_SKIP = {"name", "deal", "organization", "doctype", "owner", "creation", "modified", "modified_by"}


@frappe.whitelist()
def get_discovery(deal):
	frappe.get_doc("CRM Deal", deal).check_permission("read")
	doc = _find(deal) or frappe.new_doc("Deal Discovery", deal=deal)
	return _as_dict(doc)


@frappe.whitelist(methods=["POST"])
def save_discovery(deal, values):
	frappe.get_doc("CRM Deal", deal).check_permission("write")
	values = frappe.parse_json(values) or {}
	doc = _find(deal) or frappe.new_doc("Deal Discovery", deal=deal)
	# The form sends "" for an empty date or number; store those as empty.
	doc.update({key: (None if value == "" else value) for key, value in values.items() if key not in EDITABLE_SKIP})
	doc.save(ignore_permissions=True)
	if not doc.unanswered():
		advance_to(deal, "Discovery Done")
	return _as_dict(doc)


def find(deal):
	return _find(deal)


def _find(deal):
	name = frappe.db.get_value("Deal Discovery", {"deal": deal})
	return frappe.get_doc("Deal Discovery", name) if name else None


def _as_dict(doc):
	data = doc.as_dict(no_default_fields=True)
	data["unanswered"] = doc.unanswered()
	return data
