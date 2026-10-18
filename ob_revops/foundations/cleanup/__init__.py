"""One-time cleanup of lead and deal data: the site's old comments read back into
fields, plus fixes the model's rules would have made. Dry run by default.

    bench --site <site> execute ob_revops.foundations.cleanup.run
    bench --site <site> execute ob_revops.foundations.cleanup.run --kwargs "{'apply_on': '<site>'}"

Only empty fields are filled (an unattributed source counts as empty); nothing is
deleted or merged. Writes skip hooks, so no flow, notification or ad-platform event
fires. Every changed record gets an Info comment, and the full list of changes goes
to a CSV in the site's private files.
"""

import csv
import os

import frappe
from frappe.utils import cstr, now_datetime

from ob_revops.foundations.cleanup import records, website_notes

COMMENTS_SQL = "select reference_name, content from tabComment where reference_doctype = 'CRM Lead' and comment_type = 'Comment'"


def run(apply_on=None):
	"""`apply_on` must name this site to write; anything else is a dry run."""
	apply = apply_on == frappe.local.site
	changes = plan()
	path = write_report(changes)
	if apply:
		write(changes)
	summary = summarise(changes, path, applied=apply)
	return summary


def plan():
	"""[(doctype, name, {field: (old, new)})] for every record that changes."""
	settings = frappe.get_cached_doc("FCRM Settings")
	comments = {}
	for row in frappe.db.sql(COMMENTS_SQL, as_dict=True):
		comments.setdefault(row.reference_name, []).append(row.content)
	changes, lead_values = [], {}
	for name in frappe.get_all("CRM Lead", pluck="name", order_by="creation asc"):
		lead = frappe.get_doc("CRM Lead", name)
		fills = {**website_notes.lead_fills(lead, comments.get(name, [])), **records.lead_fixes(lead, settings)}
		lead_values[name] = {**lead.as_dict(), **fills}
		if fills:
			changes.append(("CRM Lead", name, {field: (lead.get(field), value) for field, value in fills.items()}))
	for name in frappe.get_all("CRM Deal", filters={"lead": ["is", "set"]}, pluck="name"):
		deal = frappe.get_doc("CRM Deal", name)
		fills = records.deal_fixes(deal, lead_values.get(deal.lead, {}), settings)
		if fills:
			changes.append(("CRM Deal", name, {field: (deal.get(field), value) for field, value in fills.items()}))
	return changes


def write(changes):
	for doctype, name, fields in changes:
		frappe.db.set_value(doctype, name, {field: new for field, (_old, new) in fields.items()}, update_modified=False)
		frappe.get_doc(
			{
				"doctype": "Comment",
				"comment_type": "Info",
				"reference_doctype": doctype,
				"reference_name": name,
				"content": "RevOps data cleanup filled: " + ", ".join(sorted(fields)),
			}
		).insert(ignore_permissions=True)
	frappe.db.commit()


def write_report(changes):
	folder = frappe.get_site_path("private", "files")
	os.makedirs(folder, exist_ok=True)
	path = os.path.join(folder, f"revops-cleanup-{now_datetime():%Y%m%d-%H%M%S}.csv")
	with open(path, "w", newline="") as handle:
		out = csv.writer(handle)
		out.writerow(["doctype", "name", "field", "old", "new"])
		for doctype, name, fields in changes:
			for field, (old, new) in sorted(fields.items()):
				out.writerow([doctype, name, field, cstr(old), cstr(new)])
	return path


def summarise(changes, path, applied):
	by_field = {}
	for doctype, _name, fields in changes:
		for field in fields:
			key = f"{doctype}.{field}"
			by_field[key] = by_field.get(key, 0) + 1
	return {
		"applied": applied,
		"site": frappe.local.site,
		"records": {doctype: sum(1 for change in changes if change[0] == doctype) for doctype in ("CRM Lead", "CRM Deal")},
		"fields": dict(sorted(by_field.items())),
		"report": path,
		"left_for_people": records.gaps(),
	}
