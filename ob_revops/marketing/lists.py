"""Lists: CSV import with a campaign per batch, the duplicate finder and merge, and
the dev-only tagging of old bulk imports.

Duplicates are judged on the last 10 digits of the mobile (mobile_no or phone)
and the lower-cased email — the two keys atom's duplicates actually shared.
"""

import csv
import io

import frappe
from frappe import _
from frappe.utils import cstr, now_datetime, today

from ob_revops.marketing import touch as touch_rules

LIST_SOURCE = "List Import"
MANAGER_ROLES = ("System Manager", "Sales Manager", "Marketing Manager")
# Header (lower-cased, spaces and punctuation dropped) -> CRM Lead field.
HEADER_ALIASES = {
	"first_name": ("firstname", "first", "givenname"),
	"last_name": ("lastname", "last", "surname", "familyname"),
	"lead_name": ("name", "fullname", "contactname", "contact"),
	"email": ("email", "emailaddress", "emailid", "mail", "workemail"),
	"mobile_no": ("mobile", "mobileno", "mobilenumber", "phone", "phonenumber", "contactnumber", "whatsapp", "cell"),
	"organization": ("company", "companyname", "organization", "organisation", "account", "firm"),
	"job_title": ("title", "jobtitle", "designation", "role", "position"),
	"website": ("website", "companywebsite", "url", "domain"),
	"industry": ("industry",),
}
# Fields merge may copy from a duplicate into the lead that is kept.
MERGE_FIELDS = (
	"email", "mobile_no", "phone", "organization", "job_title", "website", "industry", "territory",
	"no_of_employees", "annual_revenue", "campaign", "offer", "icp_fit", "heard_about_us",
	"utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "gclid", "fbclid", "li_fat_id",
	"landing_page", "referrer", "first_touch_on", "first_touch_source", "first_touch_medium",
	"first_touch_campaign", "first_touch_landing_page",
)


# --- import ------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def import_leads(csv_text, campaign=None, new_campaign=None, dry_run=0, lead_owner=None):
	"""Import a list. Rows whose person is already in CRM (or earlier in the file)
	are reported and skipped, never imported twice."""
	frappe.has_permission("CRM Lead", "create", throw=True)
	dry_run = frappe.utils.cint(dry_run)
	if not (campaign or cstr(new_campaign).strip()):
		frappe.throw(_("Every import belongs to a campaign: pick one or name a new one."))
	rows = _read_rows(csv_text)
	batch = f"{today()}-{frappe.generate_hash(length=5)}"
	result = {"batch": batch, "rows": len(rows), "created": 0, "duplicates": [], "errors": [], "campaign": campaign}

	seen_emails, seen_mobiles, to_create = {}, {}, []
	for number, row in enumerate(rows, start=2):
		person = _person(row)
		problem = _problem(person)
		if problem:
			result["errors"].append({"row": number, "error": problem})
			continue
		email = touch_rules.normalise_email(person.get("email"))
		mobile = touch_rules.normalise_mobile(person.get("mobile_no"))
		matches = touch_rules.find_leads(email, mobile)
		earlier = seen_emails.get(email) if email else None
		earlier = earlier or (seen_mobiles.get(mobile) if len(mobile) == 10 else None)
		if matches or earlier:
			result["duplicates"].append(
				{
					"row": number,
					"name": _display(person),
					"email": person.get("email"),
					"mobile_no": person.get("mobile_no"),
					"matches": matches,
					"reason": "already in CRM" if matches else "earlier in this file",
				}
			)
			continue
		if email:
			seen_emails[email] = number
		if len(mobile) == 10:
			seen_mobiles[mobile] = number
		to_create.append(person)

	result["created"] = len(to_create)
	if dry_run:
		return result

	campaign = campaign or _ensure_campaign(new_campaign.strip())
	result["campaign"] = campaign
	frappe.flags.in_import = True
	try:
		for person in to_create:
			frappe.get_doc(
				{
					"doctype": "CRM Lead",
					**person,
					"source": LIST_SOURCE,
					"campaign": campaign,
					"import_batch": batch,
					"lead_owner": lead_owner or None,
				}
			).insert()
	finally:
		frappe.flags.in_import = False
	return result


def _read_rows(csv_text):
	text = cstr(csv_text).lstrip("﻿")
	reader = csv.reader(io.StringIO(text))
	rows = [row for row in reader if any(cell.strip() for cell in row)]
	if not rows:
		frappe.throw(_("The file is empty."))
	header = [_field_for(cell) for cell in rows[0]]
	if not any(header):
		frappe.throw(_("No known columns. Use headers like Name, Email, Mobile, Company."))
	return [{field: cell.strip() for field, cell in zip(header, row) if field and cell.strip()} for row in rows[1:]]


def _field_for(header):
	key = "".join(ch for ch in header.lower() if ch.isalnum())
	for field, aliases in HEADER_ALIASES.items():
		if key == field.replace("_", "") or key in aliases:
			return field
	return None


def _person(row):
	person = dict(row)
	full = person.pop("lead_name", None)
	if full and not person.get("first_name"):
		first, _sep, last = full.partition(" ")
		person["first_name"] = first
		if last and not person.get("last_name"):
			person["last_name"] = last
	if person.get("email"):
		person["email"] = touch_rules.normalise_email(person["email"])
	if person.get("industry") and not frappe.db.exists("CRM Industry", person["industry"]):
		person.pop("industry")
	return person


def _problem(person):
	if not person.get("first_name"):
		return _("No name")
	if not (person.get("email") or len(touch_rules.normalise_mobile(person.get("mobile_no"))) == 10):
		return _("No email or 10-digit mobile")
	return None


def _display(person):
	return " ".join(filter(None, (person.get("first_name"), person.get("last_name"))))


def _ensure_campaign(name, status="Live"):
	if not frappe.db.exists("UTM Campaign", name):
		frappe.get_doc(
			{
				"doctype": "UTM Campaign",
				"__newname": name,
				"slug": frappe.utils.slug(name),
				"channel": LIST_SOURCE,
				"campaign_status": status,
				"start_date": today(),
			}
		).insert()
	return name


# --- duplicates --------------------------------------------------------------


@frappe.whitelist()
def find_duplicates(limit=200):
	"""Groups of leads that share a normalised mobile or email, largest first."""
	frappe.has_permission("CRM Lead", "read", throw=True)
	limit = frappe.utils.cint(limit) or 200
	mobile = touch_rules.mobile_sql("mobile_no")
	keys = frappe.db.sql(
		f"""select 'mobile' as kind, {mobile} as k, count(*) as n from `tabCRM Lead`
			where length({mobile}) = 10 group by k having n > 1
		union all
		select 'email' as kind, lower(trim(email)) as k, count(*) as n from `tabCRM Lead`
			where coalesce(email, '') != '' group by k having n > 1
		order by n desc limit %(limit)s""",
		{"limit": limit},
		as_dict=True,
	)
	groups = []
	for key in keys:
		where = f"{mobile} = %(k)s" if key.kind == "mobile" else "lower(trim(email)) = %(k)s"
		leads = frappe.db.sql(
			f"""select name, lead_name, email, mobile_no, organization, status, source, lead_owner, creation
			from `tabCRM Lead` where {where} order by creation asc""",
			{"k": key.k},
			as_dict=True,
		)
		groups.append({"kind": key.kind, "key": key.k, "leads": leads})
	return groups


@frappe.whitelist(methods=["POST"])
def merge_leads(primary, duplicates):
	"""Keep `primary`: fill its empty fields from the duplicates, then merge each
	duplicate into it so notes, tasks, comments and deals follow."""
	if not set(MANAGER_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only managers can merge leads."), frappe.PermissionError)
	duplicates = frappe.parse_json(duplicates) if isinstance(duplicates, str) else duplicates
	duplicates = [name for name in duplicates or [] if name and name != primary]
	if not duplicates:
		frappe.throw(_("Pick at least one duplicate to merge."))
	keep = frappe.get_doc("CRM Lead", primary)
	keep.check_permission("write")
	for name in duplicates:
		other = frappe.get_doc("CRM Lead", name)
		for field in MERGE_FIELDS:
			if not keep.get(field) and other.get(field):
				keep.set(field, other.get(field))
	keep.flags.ignore_mandatory = True
	keep.save(ignore_permissions=True)
	for name in duplicates:
		frappe.rename_doc("CRM Lead", name, primary, merge=True, force=True, show_alert=False)
	keep.add_comment("Comment", _("Merged duplicates: {0}").format(", ".join(duplicates)))
	return primary


# --- old bulk imports (dev only) ---------------------------------------------

# atom's three blank-source bulk imports, by creation date (CLAUDE.md).
ATOM_BULK_IMPORTS = {
	"2026-06-18": "List Import - 2026-06-18",
	"2026-06-25": "List Import - 2026-06-25",
	"2026-08-01": "List Import - 2026-08-01",
}


def tag_bulk_imports(batches=None, dry_run=1, owner="Administrator"):
	"""File the leads an admin imported on each date, with no known source, as List
	Import under one campaign per date. Returns {date: leads tagged}.

		bench --site project.localhost execute ob_revops.marketing.lists.tag_bulk_imports --kwargs "{'dry_run': 0}"

	Refuses anything but a dev site: on atom this changes real data and needs the
	user's go-ahead first (then set ob_revops_allow_bulk_tagging in site_config).
	"""
	if not (frappe.local.site.endswith(".localhost") or frappe.conf.get("ob_revops_allow_bulk_tagging")):
		frappe.throw(_("Bulk tagging is for dev sites; {0} needs an explicit go-ahead.").format(frappe.local.site))
	batches = frappe.parse_json(batches) if isinstance(batches, str) else batches or ATOM_BULK_IMPORTS
	summary = {}
	for day, campaign in batches.items():
		names = frappe.get_all(
			"CRM Lead",
			filters={
				"creation": ["between", [f"{day} 00:00:00", f"{day} 23:59:59.999999"]],
				"owner": owner,
				"source": ["in", ["", "Unattributed"]],
			},
			pluck="name",
		)
		names += frappe.get_all(
			"CRM Lead",
			filters={"creation": ["between", [f"{day} 00:00:00", f"{day} 23:59:59.999999"]], "owner": owner, "source": ["is", "not set"]},
			pluck="name",
		)
		names = sorted(set(names))
		summary[day] = len(names)
		if dry_run or not names:
			continue
		_ensure_campaign(campaign, status="Done")
		for name in names:
			frappe.db.set_value(
				"CRM Lead",
				name,
				{"source": LIST_SOURCE, "campaign": campaign, "import_batch": f"bulk-{day}"},
				update_modified=False,
			)
	return summary
