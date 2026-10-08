"""Install and migrate for the task area. Only creates what is missing, except the
form script, which is ours and is rewritten from crm_task_form.js every time."""

import json
import os

import frappe

from ob_revops.tasks.assignment import ensure_default_rules
from ob_revops.tasks.marketing import ensure_marketing_setup

FORM_SCRIPT = "OB RevOps – Task outcome and next step"

# Field -> the field it sits after, in CRM's Quick Entry layouts (tabbed or flat).
LAYOUT_FIELDS = {
	"CRM Task-Quick Entry": {"task_type": "priority", "outcome": "status"},
	"CRM Call Log-Quick Entry": {"call_outcome": "status"},
}


def after_migrate():
	ensure_marketing_setup()
	ensure_default_rules()
	ensure_layouts()
	ensure_form_script()


def ensure_layouts():
	for name, wanted in LAYOUT_FIELDS.items():
		raw = frappe.db.get_value("CRM Fields Layout", name, "layout")
		if not raw:
			continue
		layout = json.loads(raw)
		columns = [
			column
			for item in layout
			for section in item.get("sections", [item])
			for column in section.get("columns", [])
		]
		present = {field for column in columns for field in column.get("fields", [])}
		changed = False
		for fieldname, after in wanted.items():
			if fieldname in present:
				continue
			column = next((c for c in columns if after in c.get("fields", [])), columns[-1] if columns else None)
			if column is None:
				continue
			fields = column.setdefault("fields", [])
			fields.insert(fields.index(after) + 1 if after in fields else len(fields), fieldname)
			changed = True
		if changed:
			frappe.db.set_value("CRM Fields Layout", name, "layout", json.dumps(layout))


def ensure_form_script():
	with open(os.path.join(os.path.dirname(__file__), "crm_task_form.js")) as handle:
		script = handle.read()
	if frappe.db.exists("CRM Form Script", FORM_SCRIPT):
		frappe.db.set_value("CRM Form Script", FORM_SCRIPT, {"script": script, "enabled": 1})
		return
	frappe.get_doc(
		doctype="CRM Form Script",
		__newname=FORM_SCRIPT,
		dt="CRM Task",
		view="Form",
		enabled=1,
		script=script,
	).insert(ignore_permissions=True)
