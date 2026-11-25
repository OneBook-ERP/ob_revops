"""The Partners page: ERPNext's Sales Partner as OneBook's partner record, shown in CRM.

A partner is recruited as a CRM Lead of type Partner (so notes, tasks, calls and
WhatsApp work as on any lead) and becomes a Sales Partner once signed ("Make
partner"). Client leads and deals name the partner who brought them in
`referral_partner`; a won deal's commission is worked out by `sales.handoff`.
Partner leads never become deals: a partnership has no fee, MRR or proposal, and
would distort the pipeline.

Commission rate and fixed payouts are money (permlevel 1): people without access
get None for every money figure.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from ob_revops.fields.sales import (
	PARTNER_CATEGORIES,
	PARTNER_KINDS,
	PARTNER_PROFESSIONS,
	PARTNER_STATUSES,
	PAYOUT_BASES,
)

PARTNER = "Sales Partner"
PARTNER_LEAD_TYPE = "Partner"
FIELDS = [
	"name",
	"partner_name",
	"partner_kind",
	"partner_category",
	"profession",
	"partner_status",
	"partner_owner",
	"payout_basis",
	"agreement_signed_on",
	"agreement_valid_until",
	"partner_email",
	"partner_mobile",
	"crm_lead",
	"crm_organization",
	"territory",
]
MONEY = ("commission_rate", "payout_amount")
EDITABLE = (*FIELDS[2:], *MONEY)
DETAIL_LIMIT = 100


def sees_money():
	meta = frappe.get_meta(PARTNER)
	return meta.get_field("commission_rate").permlevel in meta.get_permlevel_access("read")


@frappe.whitelist()
def get_partners():
	"""Every partner with what they brought in: leads, deals, wins, won value, commission."""
	frappe.has_permission(PARTNER, "read", throw=True)
	money = sees_money()
	rows = frappe.get_list(PARTNER, fields=FIELDS + (list(MONEY) if money else []), order_by="partner_name asc", limit=500)
	names = [row.name for row in rows]
	leads = _counts("CRM Lead", names, {"leads": "count(*)"})
	deals = _counts(
		"CRM Deal",
		names,
		{
			"deals": "count(*)",
			"won": f"sum(status in ({_won_sql()}))",
			"won_value": f"sum(if(status in ({_won_sql()}), deal_value, 0))",
			"commission": f"sum(if(status in ({_won_sql()}), commission_amount, 0))",
		},
	)
	for row in rows:
		row.update({"leads": 0, "deals": 0, "won": 0, "won_value": 0, "commission": 0})
		row.update(leads.get(row.name, {}))
		row.update(deals.get(row.name, {}))
		if not money:
			row.update({"commission": None, "commission_rate": None, "payout_amount": None})
	return rows


@frappe.whitelist()
def get_partner(name):
	doc = frappe.get_doc(PARTNER, name)
	doc.check_permission("read")
	money = sees_money()
	partner = {field: doc.get(field) for field in FIELDS + (list(MONEY) if money else [])}
	partner["owner_name"] = frappe.utils.get_fullname(doc.partner_owner) if doc.get("partner_owner") else None
	leads = frappe.get_list(
		"CRM Lead",
		filters={"referral_partner": name},
		fields=["name", "lead_name", "organization", "status", "source", "lead_owner", "creation"],
		order_by="creation desc",
		limit=DETAIL_LIMIT,
	)
	deal_fields = ["name", "organization", "status", "deal_value", "deal_owner", "creation"]
	deals = frappe.get_list(
		"CRM Deal",
		filters={"referral_partner": name},
		fields=deal_fields + (["commission_amount"] if money else []),
		order_by="creation desc",
		limit=DETAIL_LIMIT,
	)
	return {"partner": partner, "leads": leads, "deals": deals, "sees_money": money}


@frappe.whitelist(methods=["POST"])
def save_partner(values, name=None):
	values = frappe.parse_json(values) if isinstance(values, str) else dict(values)
	doc = frappe.get_doc(PARTNER, name) if name else frappe.new_doc(PARTNER)
	if not name:
		doc.partner_name = (values.get("partner_name") or "").strip()
		if not doc.partner_name:
			frappe.throw(_("Name the partner."))
	for field in EDITABLE:
		if field in values and (field not in MONEY or sees_money()):
			doc.set(field, values[field] or None)
	doc.territory = doc.territory or _default_territory()
	# ERPNext requires a rate; 0 until a manager sets the terms.
	doc.commission_rate = flt(doc.commission_rate)
	doc.save()
	return doc.name


@frappe.whitelist()
def get_partner_leads():
	"""Partner leads not yet made into a partner: the recruiting pipeline."""
	frappe.has_permission("CRM Lead", "read", throw=True)
	return frappe.get_list(
		"CRM Lead",
		filters={"custom_lead_type": PARTNER_LEAD_TYPE, "partner_record": ["is", "not set"]},
		fields=["name", "lead_name", "organization", "status", "lead_owner", "mobile_no", "email", "creation"],
		order_by="creation desc",
		limit=500,
	)


@frappe.whitelist(methods=["POST"])
def make_partner(lead, category=None, profession=None):
	"""The signed partner, made from their partner lead; the lead keeps the link."""
	frappe.has_permission(PARTNER, "create", throw=True)
	doc = frappe.get_doc("CRM Lead", lead)
	doc.check_permission("write")
	if doc.get("custom_lead_type") != PARTNER_LEAD_TYPE:
		frappe.throw(_("Only a lead of type Partner can be made a partner."))
	if doc.get("partner_record"):
		return doc.partner_record
	kind = "Organization" if doc.organization else "Individual"
	partner = frappe.get_doc(
		{
			"doctype": PARTNER,
			"partner_name": _unique_name(doc.organization or doc.lead_name or doc.name),
			"partner_kind": kind,
			"partner_category": category or "Referral",
			"profession": profession,
			"partner_status": "Onboarding",
			"partner_owner": doc.lead_owner,
			"partner_email": doc.email,
			"partner_mobile": doc.mobile_no,
			"crm_lead": doc.name,
			"crm_organization": doc.organization if frappe.db.exists("CRM Organization", doc.organization or "") else None,
			"territory": _default_territory(),
			"commission_rate": 0,
		}
	).insert()
	frappe.db.set_value("CRM Lead", doc.name, "partner_record", partner.name)
	return partner.name


@frappe.whitelist()
def get_options():
	return {
		"kinds": PARTNER_KINDS,
		"categories": PARTNER_CATEGORIES,
		"professions": PARTNER_PROFESSIONS,
		"statuses": PARTNER_STATUSES,
		"payout_bases": PAYOUT_BASES,
		"sees_money": sees_money(),
		# Sales Users can read partners but not make them; the page hides what they can't do.
		"can_create": bool(frappe.has_permission(PARTNER, "create")),
		"users": frappe.get_all(
			"User", filters={"enabled": 1, "user_type": "System User"}, fields=["name", "full_name"], order_by="full_name asc", limit=500
		),
	}


@frappe.whitelist()
def can_create():
	return bool(frappe.has_permission(PARTNER, "create"))


def deal_before_insert(doc, method=None):
	"""CRM Deal before_insert: a partner lead is never converted, whatever screen tries."""
	if doc.get("lead") and frappe.db.get_value("CRM Lead", doc.lead, "custom_lead_type") == PARTNER_LEAD_TYPE:
		frappe.throw(_("A partner lead isn't converted to a deal. Use Make partner instead."))


def _counts(doctype, partners, aggregates):
	if not partners:
		return {}
	select = ", ".join(f"{expression} as {alias}" for alias, expression in aggregates.items())
	rows = frappe.db.sql(
		f"select referral_partner, {select} from `tab{doctype}` where referral_partner in %(partners)s group by referral_partner",
		{"partners": partners},
		as_dict=True,
	)
	return {row.pop("referral_partner"): {key: flt(value) if key in ("won_value", "commission") else cint(value) for key, value in row.items()} for row in rows}


def _won_sql():
	statuses = frappe.get_all("CRM Deal Status", filters={"type": "Won"}, pluck="name") or ["Won"]
	return ", ".join(frappe.db.escape(status) for status in statuses)


def _unique_name(base):
	"""Sales Partner is named by partner_name; two people can share one."""
	name, suffix = base.strip(), 2
	while frappe.db.exists(PARTNER, name):
		name, suffix = f"{base.strip()} ({suffix})", suffix + 1
	return name


def _default_territory():
	return frappe.db.get_single_value("Selling Settings", "territory") or frappe.db.get_value(
		"Territory", {"is_group": 0}, "name"
	) or "All Territories"
