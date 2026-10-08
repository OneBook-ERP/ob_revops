"""Measure and Optimise: cost per lead and per MQL by campaign, and the campaigns
whose cost per lead is above target.

Leads are counted by their created date (cohorts by lead-created month, see
CLAUDE.md), and the MQL and SQL counts are of those same leads. Spend comes from
the marketing area's Ad Spend Daily in INR.
"""

import frappe
from frappe import _
from frappe.utils import flt

MONEY_ROLES = ("Marketing Manager", "Sales Manager", "System Manager")
MONEY_KEYS = ("budget", "spend", "cpl", "cost_per_mql", "target_cpl")
CAMPAIGN_FIELDS = ("name", "budget", "start_date", "end_date")
CYCLE_CAMPAIGN_FIELDS = ("campaign_status", "campaign_owner", "target_leads", "target_mqls", "target_cpl")


@frappe.whitelist()
def get_campaign_metrics(campaigns=None, from_date=None, to_date=None):
	"""One row per campaign: leads, MQLs, SQLs, spend, CPL, cost per MQL, targets.

	`campaigns` is a list of UTM Campaign names (all when empty); the dates bound
	both the lead's created date and the spend date. Money keys are None for
	people outside MONEY_ROLES.
	"""
	frappe.has_permission("UTM Campaign", "read", throw=True)
	rows = campaign_rows(frappe.parse_json(campaigns) if isinstance(campaigns, str) else campaigns)
	names = [row.name for row in rows]
	funnel = funnel_by_campaign(names, from_date, to_date)
	spend = spend_by_campaign(names, from_date, to_date)
	metrics = [_metrics(row, funnel.get(row.name, {}), flt(spend.get(row.name))) for row in rows]
	return metrics if can_see_money() else [_without_money(row) for row in metrics]


@frappe.whitelist()
def get_optimise_signals(from_date=None, to_date=None):
	"""Campaigns still running whose cost per lead is above their target."""
	rows = get_campaign_metrics(from_date=from_date, to_date=to_date)
	return [
		{**row, "signal": _("Cost per lead {0} is above target {1}").format(row["cpl"], row["target_cpl"])}
		for row in rows
		if row["over_target_cpl"] and row.get("campaign_status") != "Done"
	]


def campaign_rows(names=None):
	meta = frappe.get_meta("UTM Campaign")
	fields = [*CAMPAIGN_FIELDS, *(f for f in CYCLE_CAMPAIGN_FIELDS if meta.has_field(f))]
	filters = {"name": ["in", names]} if names else {}
	return frappe.get_all("UTM Campaign", filters=filters, fields=fields, order_by="start_date desc, name asc")


def funnel_by_campaign(names, from_date=None, to_date=None):
	if not names:
		return {}
	lead = frappe.qb.DocType("CRM Lead")
	query = (
		frappe.qb.from_(lead)
		.select(
			lead.campaign,
			frappe.query_builder.functions.Count("*").as_("leads"),
			frappe.query_builder.functions.Sum(lead.mql).as_("mqls"),
			frappe.query_builder.functions.Sum(lead.converted).as_("sqls"),
		)
		.where(lead.campaign.isin(names))
		.groupby(lead.campaign)
	)
	if frappe.get_meta("CRM Lead").has_field("custom_lead_type"):
		# Partner leads stay out of the client funnel and its costs.
		query = query.where(frappe.query_builder.functions.Coalesce(lead.custom_lead_type, "") != "Partner")
	if from_date:
		query = query.where(lead.creation >= from_date)
	if to_date:
		query = query.where(lead.creation < frappe.utils.add_days(to_date, 1))
	return {row.campaign: row for row in query.run(as_dict=True)}


def spend_by_campaign(names, from_date=None, to_date=None):
	"""INR spend per campaign from Ad Spend Daily; empty until that doctype exists."""
	if not names or not frappe.db.table_exists("Ad Spend Daily"):
		return {}
	conditions = ["campaign in %(names)s"]
	if from_date:
		conditions.append("date >= %(from_date)s")
	if to_date:
		conditions.append("date <= %(to_date)s")
	# spend_inr is the normalised figure; a row imported before conversion only has spend.
	rows = frappe.db.sql(
		f"""
		select campaign, sum(if(ifnull(spend_inr, 0) = 0, spend, spend_inr)) as spend
		from `tabAd Spend Daily`
		where {" and ".join(conditions)}
		group by campaign
		""",
		{"names": names, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)
	return {row.campaign: flt(row.spend) for row in rows}


def can_see_money(user=None):
	return bool(set(MONEY_ROLES) & set(frappe.get_roles(user)))


def _metrics(campaign, funnel, spend):
	leads, mqls = int(funnel.get("leads") or 0), int(funnel.get("mqls") or 0)
	cpl = flt(spend / leads, 2) if leads and spend else None
	target_cpl = flt(campaign.get("target_cpl")) or None
	return {
		"campaign": campaign.name,
		"campaign_status": campaign.get("campaign_status"),
		"campaign_owner": campaign.get("campaign_owner"),
		"start_date": campaign.start_date,
		"end_date": campaign.end_date,
		"budget": flt(campaign.budget),
		"spend": spend,
		"leads": leads,
		"mqls": mqls,
		"sqls": int(funnel.get("sqls") or 0),
		"target_leads": campaign.get("target_leads") or 0,
		"target_mqls": campaign.get("target_mqls") or 0,
		"target_cpl": target_cpl,
		"cpl": cpl,
		"cost_per_mql": flt(spend / mqls, 2) if mqls and spend else None,
		"over_target_cpl": bool(cpl and target_cpl and cpl > target_cpl),
	}


def _without_money(row):
	return {**row, **dict.fromkeys(MONEY_KEYS)}
