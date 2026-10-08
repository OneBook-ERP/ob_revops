"""One deal's whole sales cycle, for the Sales Cycle page's deal view."""

import frappe
from frappe.utils import date_diff, flt, now_datetime

from ob_revops.sales import board, checklist, discovery
from ob_revops.sales.after_sale import revenue_retention
from ob_revops.sales.proposal import APPROVER_ROLES
from ob_revops.sales.settings import setting
from ob_revops.sales.stages import PIPELINE

DEAL_FIELDS = (
	"name",
	"organization",
	"status",
	"deal_owner",
	"lead",
	"source",
	"currency",
	"deal_value",
	"implementation_fee",
	"hosting_mrr",
	"support_amc",
	"expected_closure_date",
	"follow_up_on",
	"lost_reason",
	"erpnext_customer",
	"proposal_quotation",
	"proposal_discount",
	"discount_approval",
	"discount_approved_by",
	"discount_approved_on",
	"contract",
	"won_project",
	"hosting_start",
	"renewal_date",
	"mrr_at_win",
	"churned",
	"churned_on",
	"churn_reason",
	"renewal_task",
	"winback_task",
	"expansion_of",
	"referral_partner",
	"referred_by_customer",
	"commission_rate",
	"commission_amount",
)


@frappe.whitelist()
def get_deal_cycle(deal):
	doc = frappe.get_doc("CRM Deal", deal)
	doc.check_permission("read")
	result = checklist.evaluate(doc)
	visible = board.readable(doc)
	entered = board.entered_stage_on(doc)
	return {
		"deal": {field: visible.get(field) for field in DEAL_FIELDS},
		"pipeline": [*PIPELINE, "Won"],
		"entered_stage_on": entered,
		"days_in_stage": max(date_diff(now_datetime(), entered), 0),
		"history": board.stage_history(doc),
		"checklist": result["stages"],
		"next_action": result["next_action"],
		"discovery": discovery.get_discovery(deal),
		"quotations": _quotations(deal),
		"approval": {
			"threshold": flt(setting("discount_approval_threshold")),
			"can_decide": bool(set(APPROVER_ROLES) & set(frappe.get_roles())),
		},
		"contract": _contract(doc.get("contract")),
		"project": _project(doc.get("won_project")),
		"retention": revenue_retention(doc.erpnext_customer) if doc.get("erpnext_customer") else None,
		"can_write": bool(doc.has_permission("write")),
	}


def _quotations(deal):
	rows = frappe.get_all(
		"Quotation",
		filters={"crm_deal": deal},
		fields=["name", "status", "docstatus", "grand_total", "currency", "transaction_date"],
		order_by="creation desc",
	)
	for row in rows:
		row["url"] = f"/app/quotation/{row.name}"
	return rows


def _contract(name):
	if not name:
		return None
	row = frappe.db.get_value("Contract", name, ["name", "status", "is_signed", "start_date", "end_date"], as_dict=True)
	if row:
		row["url"] = f"/app/contract/{name}"
	return row


def _project(name):
	if not name:
		return None
	row = frappe.db.get_value(
		"Project", name, ["name", "project_name", "delivery_stage", "percent_complete", "project_owner"], as_dict=True
	)
	if row:
		row["url"] = f"/app/project/{name}"
	return row
