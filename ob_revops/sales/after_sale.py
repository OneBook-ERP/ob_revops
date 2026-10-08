"""After the sale: hosting renewals, churn, expansion deals and net revenue retention.

A Won deal carries its customer's hosting: `mrr_at_win`, `renewal_date`,
`churned`. Upsells are their own deals (source Existing Customer) pointing at
the deal they grow through `expansion_of`, on the same ERPNext customer.
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, flt, get_datetime, today

from ob_revops.sales.settings import setting


def book_renewal_tasks():
	"""Daily: a task for the owner when a hosting renewal comes inside the notice window."""
	horizon = add_days(today(), setting("renewal_notice_days"))
	for deal in frappe.get_all(
		"CRM Deal",
		filters={
			"renewal_date": ["between", ("2000-01-01", horizon)],
			"churned": 0,
			"renewal_task": ["is", "not set"],
		},
		fields=["name", "organization", "deal_owner", "renewal_date", "hosting_mrr"],
	):
		frappe.db.set_value("CRM Deal", deal.name, "renewal_task", _renewal_task(deal))


@frappe.whitelist(methods=["POST"])
def mark_renewed(deal):
	doc = frappe.get_doc("CRM Deal", deal)
	doc.check_permission("write")
	renewal = doc.renewal_date or today()
	frappe.db.set_value(
		"CRM Deal",
		deal,
		{"renewal_date": add_months(renewal, setting("hosting_term_months")), "renewal_task": None},
	)


@frappe.whitelist(methods=["POST"])
def mark_churned(deal, reason=None):
	frappe.get_doc("CRM Deal", deal).check_permission("write")
	frappe.db.set_value("CRM Deal", deal, {"churned": 1, "churned_on": today(), "churn_reason": reason})


@frappe.whitelist(methods=["POST"])
def create_expansion(deal):
	won = frappe.get_doc("CRM Deal", deal)
	won.check_permission("read")
	if not won.erpnext_customer:
		frappe.throw(_("Only a won deal with a customer can be expanded."))
	upsell = frappe.get_doc(
		doctype="CRM Deal",
		organization=won.organization,
		source="Existing Customer",
		status="Meeting to Book",
		deal_owner=won.deal_owner or frappe.session.user,
		expansion_of=won.name,
		erpnext_customer=won.erpnext_customer,
		currency=won.currency,
		territory=won.territory,
		industry=won.industry,
		referral_partner=won.referral_partner,
		contacts=[{"contact": row.contact, "is_primary": row.is_primary} for row in won.contacts],
	)
	upsell.insert()
	return upsell.name


@frappe.whitelist()
def revenue_retention(customer):
	"""Net revenue retention on hosting MRR: (start + expansion - churn) / start."""
	won = frappe.get_list(
		"CRM Deal",
		filters={"erpnext_customer": customer, "status": ["in", _won_statuses()]},
		fields=["name", "mrr_at_win", "expansion_of", "churned"],
	)
	starting = sum(flt(d.mrr_at_win) for d in won if not d.expansion_of)
	expansion = sum(flt(d.mrr_at_win) for d in won if d.expansion_of)
	churned = sum(flt(d.mrr_at_win) for d in won if d.churned)
	return {
		"customer": customer,
		"starting_mrr": starting,
		"expansion_mrr": expansion,
		"churned_mrr": churned,
		"current_mrr": starting + expansion - churned,
		"nrr": flt((starting + expansion - churned) / starting * 100, 1) if starting else None,
		"deals": won,
	}


def _won_statuses():
	return frappe.get_all("CRM Deal Status", filters={"type": "Won"}, pluck="name")


def _renewal_task(deal):
	values = dict(
		doctype="CRM Task",
		title=_("Hosting renewal: {0}").format(deal.organization or deal.name),
		description=_("Hosting renews on {0}. Confirm, and log any change in MRR.").format(deal.renewal_date),
		assigned_to=deal.deal_owner,
		due_date=get_datetime(f"{add_days(deal.renewal_date, -7)} 10:00:00"),
		status="Todo",
		priority="High",
		reference_doctype="CRM Deal",
		reference_docname=deal.name,
	)
	if frappe.get_meta("CRM Task").has_field("task_type"):
		values["task_type"] = "Follow-up"
	return frappe.get_doc(values).insert(ignore_permissions=True).name
