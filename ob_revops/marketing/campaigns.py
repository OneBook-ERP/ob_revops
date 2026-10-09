"""The Campaigns page: UTM Campaign records with their status, owner, offer and
landing page, and what each produced — leads, MQLs, deals, spend and tasks.

Spend is money (permlevel 1 on Ad Spend Daily): people without access to it get
`None` for every spend figure rather than a misleading zero.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from ob_revops.fields.marketing import CAMPAIGN_STATUSES

EDITABLE = ("channel", "campaign_status", "campaign_owner", "offer", "landing_page", "start_date", "end_date", "campaign_description", "slug")
CAMPAIGN_FIELDS = ["name", "slug", "channel", "campaign_status", "campaign_owner", "offer", "landing_page", "start_date", "end_date", "campaign_description", "modified"]
DETAIL_LIMIT = 100


def can_see_spend():
	if not frappe.has_permission("Ad Spend Daily", "read"):
		return False
	meta = frappe.get_meta("Ad Spend Daily")
	return meta.get_field("spend_inr").permlevel in meta.get_permlevel_access("read")


@frappe.whitelist()
def get_campaigns():
	frappe.has_permission("UTM Campaign", "read", throw=True)
	rows = frappe.get_list("UTM Campaign", fields=CAMPAIGN_FIELDS, order_by="modified desc", limit=500)
	names = [row.name for row in rows]
	leads = _grouped("CRM Lead", names, {"leads": "count(*)", "mqls": "sum(mql)"})
	deals = _grouped("CRM Deal", names, {"deals": "count(*)", "won": f"sum(status in ({_won_statuses_sql()}))", "won_value": f"sum(if(status in ({_won_statuses_sql()}), deal_value, 0))"})
	spend = _grouped("Ad Spend Daily", names, {"spend_inr": "sum(spend_inr)", "clicks": "sum(clicks)"}) if can_see_spend() else None
	for row in rows:
		row.update({key: cint(value) for key, value in leads.get(row.name, {"leads": 0, "mqls": 0}).items()})
		row.update(deals.get(row.name, {"deals": 0, "won": 0, "won_value": 0}))
		row["campaign_status"] = row.campaign_status or "Planned"
		_add_spend(row, spend)
	return rows


@frappe.whitelist()
def get_campaign(name):
	doc = frappe.get_doc("UTM Campaign", name)
	doc.check_permission("read")
	campaign = {field: doc.get(field) for field in CAMPAIGN_FIELDS}
	campaign["campaign_status"] = campaign["campaign_status"] or "Planned"
	campaign["owner_name"] = frappe.utils.get_fullname(doc.campaign_owner) if doc.get("campaign_owner") else None
	leads = frappe.get_list(
		"CRM Lead",
		filters={"campaign": name},
		fields=["name", "lead_name", "organization", "status", "source", "offer", "lead_owner", "mql", "icp_fit", "lead_temperature", "creation"],
		order_by="creation desc",
		limit=DETAIL_LIMIT,
	)
	deals = frappe.get_list(
		"CRM Deal",
		filters={"campaign": name},
		fields=["name", "organization", "status", "deal_value", "deal_owner", "creation"],
		order_by="creation desc",
		limit=DETAIL_LIMIT,
	)
	spend = None
	if can_see_spend():
		spend = frappe.db.sql(
			"""select platform, sum(spend_inr) as spend_inr, sum(clicks) as clicks, sum(impressions) as impressions,
				sum(platform_leads) as platform_leads, min(date) as first_day, max(date) as last_day
			from `tabAd Spend Daily` where campaign = %(name)s group by platform order by spend_inr desc""",
			{"name": name},
			as_dict=True,
		)
	tasks = []
	if frappe.has_permission("Task", "read"):
		tasks = frappe.get_list(
			"Task",
			filters={"context_doctype": "UTM Campaign", "context_record": name},
			fields=["name", "subject", "status", "exp_end_date", "_assign", "project"],
			order_by="exp_end_date asc",
			limit=DETAIL_LIMIT,
		)
	totals = {
		"leads": frappe.db.count("CRM Lead", {"campaign": name}),
		"mqls": frappe.db.count("CRM Lead", {"campaign": name, "mql": 1}),
		"deals": frappe.db.count("CRM Deal", {"campaign": name}),
		"won": frappe.db.count("CRM Deal", {"campaign": name, "status": ["in", _won_statuses()]}),
	}
	_add_spend(totals, {name: {"spend_inr": sum(flt(s.spend_inr) for s in spend)}} if spend is not None else None, key=name)
	return {"campaign": campaign, "totals": totals, "leads": leads, "deals": deals, "spend": spend, "tasks": tasks}


@frappe.whitelist(methods=["POST"])
def save_campaign(values, name=None):
	"""Create (values.name) or update a campaign's marketing fields. Budget and
	targets belong to the cycle area's plan panel, not here."""
	values = frappe.parse_json(values) if isinstance(values, str) else dict(values)
	if values.get("campaign_status") and values["campaign_status"] not in CAMPAIGN_STATUSES:
		frappe.throw(_("Unknown status {0}.").format(values["campaign_status"]))
	if name:
		doc = frappe.get_doc("UTM Campaign", name)
	else:
		new_name = cstr(values.get("name")).strip()
		if not new_name:
			frappe.throw(_("Name the campaign."))
		doc = frappe.new_doc("UTM Campaign")
		doc.set("__newname", new_name)
		doc.slug = values.get("slug") or new_name
	for field in EDITABLE:
		if field in values:
			doc.set(field, values[field] or None)
	doc.campaign_status = doc.campaign_status or "Planned"
	doc.save()
	return doc.name


@frappe.whitelist(methods=["POST"])
def set_status(name, status):
	if status not in CAMPAIGN_STATUSES:
		frappe.throw(_("Unknown status {0}.").format(status))
	doc = frappe.get_doc("UTM Campaign", name)
	doc.campaign_status = status
	doc.save()
	return status


@frappe.whitelist()
def get_options():
	"""Choices for the campaign form."""
	return {
		"statuses": CAMPAIGN_STATUSES,
		"channels": frappe.get_all("CRM Lead Source", fields=["name", "channel_group"], order_by="channel_group asc, name asc"),
		"offers": frappe.get_all("Lead Offer", filters={"disabled": 0}, pluck="name", order_by="name asc"),
		"campaigns": frappe.get_list("UTM Campaign", pluck="name", order_by="modified desc", limit=500),
		"users": frappe.get_all("User", filters={"enabled": 1, "user_type": "System User"}, fields=["name", "full_name"], order_by="full_name asc", limit=500),
	}


def _grouped(doctype, names, aggregates):
	if not names:
		return {}
	columns = ", ".join(f"{expression} as `{alias}`" for alias, expression in aggregates.items())
	rows = frappe.db.sql(
		f"select campaign, {columns} from `tab{doctype}` where campaign in %(names)s group by campaign",
		{"names": names},
		as_dict=True,
	)
	return {row.pop("campaign"): row for row in rows}


def _won_statuses():
	return frappe.get_all("CRM Deal Status", filters={"type": "Won"}, pluck="name") or ["Won"]


def _won_statuses_sql():
	return ", ".join(frappe.db.escape(status) for status in _won_statuses())


def _add_spend(row, spend, key=None):
	if spend is None:
		row.update({"spend_inr": None, "cpl": None, "cost_per_mql": None})
		return
	value = flt((spend.get(key or row.get("name")) or {}).get("spend_inr"))
	row["spend_inr"] = value
	row["cpl"] = value / row["leads"] if row.get("leads") else None
	row["cost_per_mql"] = value / row["mqls"] if row.get("mqls") else None
