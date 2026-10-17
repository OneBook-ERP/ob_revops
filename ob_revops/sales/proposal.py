"""Proposal: an ERPNext Quotation made from the deal's value split, and the
discount approval that gates Ready to Close."""

import frappe
from frappe import _
from frappe.utils import flt, now_datetime, today

from ob_revops.sales.customer import ensure_customer
from ob_revops.sales.items import sales_items
from ob_revops.sales.settings import setting
from ob_revops.sales.stages import advance_to
from ob_revops.tasks.notify import notify

GATED_STAGES = ("Ready to Close", "Won")
BLOCKING = ("Pending", "Rejected")
APPROVER_ROLES = ("Sales Manager", "System Manager")


@frappe.whitelist(methods=["POST"])
def create_proposal(deal, discount=0):
	doc = frappe.get_doc("CRM Deal", deal)
	doc.check_permission("write")
	if not (flt(doc.implementation_fee) or flt(doc.hosting_mrr) or flt(doc.support_amc)):
		frappe.throw(_("Fill in the implementation fee, hosting MRR or AMC before making a proposal."))
	customer = ensure_customer(deal)
	quotation = _quotation(doc, customer, flt(discount))
	frappe.db.set_value("CRM Deal", deal, "proposal_quotation", quotation.name)
	sync_discount(quotation)
	advance_to(deal, "Proposal Sent")
	return quotation.name


@frappe.whitelist(methods=["POST"])
def decide_discount(deal, approve):
	if not set(APPROVER_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only a Sales Manager can approve a discount."), frappe.PermissionError)
	approval = "Approved" if frappe.parse_json(approve) else "Rejected"
	frappe.db.set_value(
		"CRM Deal",
		deal,
		{
			"discount_approval": approval,
			"discount_approved_by": frappe.session.user,
			"discount_approved_on": now_datetime(),
		},
	)
	owner = frappe.db.get_value("CRM Deal", deal, "deal_owner")
	notify(owner, _("Discount on {0}: {1}").format(deal, _(approval)), "CRM Deal", deal)
	return approval


def guard_stage(doc, method=None):
	"""CRM Deal validate: a pending or rejected discount keeps the deal out of closing."""
	if not doc.has_value_changed("status") or doc.status not in GATED_STAGES:
		return
	if doc.get("discount_approval") in BLOCKING:
		frappe.throw(
			_("The proposal's {0}% discount is {1}: a Sales Manager has to approve it before {2}.").format(
				flt(doc.proposal_discount, 1), _(doc.discount_approval).lower(), _(doc.status)
			)
		)


def on_quotation_change(doc, method=None):
	"""Quotation on_update / on_submit: an edited discount is judged again."""
	if doc.get("crm_deal") and frappe.db.get_value("CRM Deal", doc.crm_deal, "proposal_quotation") == doc.name:
		sync_discount(doc)


def sync_discount(quotation):
	deal = frappe.db.get_value(
		"CRM Deal", quotation.crm_deal, ["name", "proposal_discount", "discount_approval"], as_dict=True
	)
	discount = discount_of(quotation)
	values = {"proposal_discount": discount, "discount_approval": _approval(deal, discount)}
	if values["discount_approval"] != deal.discount_approval:
		values.update(discount_approved_by=None, discount_approved_on=None)
		if values["discount_approval"] == "Pending":
			_ask_managers(deal.name, discount)
	frappe.db.set_value("CRM Deal", deal.name, values)


def discount_of(quotation):
	"""Percent off list: item discounts and the additional discount together."""
	listed = sum(flt(row.qty) * flt(row.price_list_rate or row.rate) for row in quotation.items)
	if not listed:
		return 0
	final = flt(quotation.total) - flt(quotation.discount_amount)
	return flt(max(listed - final, 0) / listed * 100, 2)


def _approval(deal, discount):
	if discount <= flt(setting("discount_approval_threshold")):
		return "Not Needed"
	# A decision stands while the discount does not grow past what was decided.
	if deal.discount_approval in ("Approved", "Rejected") and discount <= flt(deal.proposal_discount) + 0.01:
		return deal.discount_approval
	return "Pending"


def _ask_managers(deal, discount):
	managers = frappe.get_all(
		"Has Role",
		filters={"role": "Sales Manager", "parenttype": "User", "parent": ["not in", ("Administrator", "Guest")]},
		pluck="parent",
		distinct=True,
	)
	for user in managers:
		if frappe.db.get_value("User", user, "enabled"):
			notify(user, _("{0} needs approval for a {1}% discount").format(deal, discount), "CRM Deal", deal)


def _quotation(deal, customer, discount):
	items = sales_items()
	lines = [
		(items["implementation"], 1, deal.implementation_fee, _("Implementation of ERPNext")),
		(items["hosting"], 12, deal.hosting_mrr, _("Managed hosting, per month, first 12 months")),
		(items["amc"], 1, deal.support_amc, _("Support AMC, first year")),
	]
	quotation = frappe.get_doc(
		doctype="Quotation",
		quotation_to="Customer",
		party_name=customer,
		company=company(),
		transaction_date=today(),
		crm_deal=deal.name,
		currency=deal.currency or None,
		additional_discount_percentage=discount or 0,
		apply_discount_on="Net Total",
		items=[
			{"item_code": code, "qty": qty, "rate": flt(rate), "price_list_rate": flt(rate), "description": text}
			for code, qty, rate, text in lines
			if flt(rate)
		],
	)
	quotation.insert(ignore_permissions=True)
	return quotation


def company():
	return (
		setting("sales_company")
		or frappe.db.get_single_value("ERPNext CRM Settings", "erpnext_company")
		or frappe.defaults.get_user_default("Company")
		or frappe.db.get_single_value("Global Defaults", "default_company")
	)
