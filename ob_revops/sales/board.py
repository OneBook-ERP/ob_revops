"""The Sales Cycle page: deals by stage with time in stage, exit criteria and
next action; one deal's whole cycle; leads suggested as Unresponsive."""

import frappe
from frappe.utils import cint, date_diff, get_datetime, now_datetime

from ob_revops.sales import cadence, checklist
from ob_revops.sales.settings import setting
from ob_revops.sales.stages import PIPELINE

BOARD_STAGES = [*PIPELINE, "Stalled"]
CARD_FIELDS = [
	"name",
	"organization",
	"status",
	"deal_owner",
	"deal_value",
	"hosting_mrr",
	"implementation_fee",
	"currency",
	"expected_closure_date",
	"discount_approval",
	"proposal_discount",
	"creation",
]
BOARD_LIMIT = 300


@frappe.whitelist()
def get_board(scope="mine"):
	owner = frappe.session.user if scope == "mine" else None
	filters = {"status": ["in", BOARD_STAGES]}
	if owner:
		filters["deal_owner"] = owner
	names = frappe.get_list("CRM Deal", filters=filters, pluck="name", limit=BOARD_LIMIT, order_by="modified desc")
	cards = [deal_card(frappe.get_doc("CRM Deal", name)) for name in names]
	return {
		"stages": [_stage(status, cards) for status in BOARD_STAGES],
		"unresponsive_leads": cadence.unresponsive_leads(owner=owner),
		"max_contact_attempts": setting("max_contact_attempts"),
	}


def deal_card(deal):
	result = checklist.evaluate(deal)
	current = result["stages"].get(deal.status, [])
	entered = entered_stage_on(deal)
	visible = readable(deal)
	return {
		**{field: visible.get(field) for field in CARD_FIELDS},
		"entered_stage_on": entered,
		"days_in_stage": max(date_diff(now_datetime(), entered), 0),
		"criteria_met": sum(1 for c in current if c["met"]),
		"criteria_total": len(current),
		"next_action": result["next_action"],
	}


def readable(deal):
	"""The deal as this user may read it: fields on a permlevel they lack
	(the value split, see foundations/permissions.py) come back empty."""
	copy = frappe.copy_doc(deal, ignore_no_copy=True)
	copy.name = deal.name
	copy.apply_fieldlevel_read_permissions()
	return copy


def entered_stage_on(deal):
	"""CRM keeps an open row for the current stage at the end of status_change_log."""
	for row in reversed(deal.status_change_log or []):
		if row.get("from") == deal.status and not row.to:
			return get_datetime(row.from_date)
	return get_datetime(deal.creation)


def stage_history(deal):
	return [
		{
			"status": row.get("from"),
			"from_date": row.from_date,
			"to_date": row.to_date,
			"days": round(cint(row.duration) / 86400, 1) if row.duration else None,
		}
		for row in deal.status_change_log or []
		if row.get("from")
	]


def _stage(status, cards):
	deals = [card for card in cards if card["status"] == status]
	return {
		"status": status,
		"deals": deals,
		"count": len(deals),
		"value": sum(card["deal_value"] or 0 for card in deals),
		"criteria": [c.label for c in checklist.CRITERIA.get(status, [])],
	}
