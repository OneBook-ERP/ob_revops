"""Exit criteria per deal stage, worked out from the deal's own records.

Advisory: the board shows what is left and the first gap is the deal's next
action. Only the discount approval is enforced (proposal.guard_stage).
"""

from types import SimpleNamespace

import frappe
from frappe import _
from frappe.utils import flt, get_datetime, now_datetime

from ob_revops.sales import discovery
from ob_revops.sales.stages import next_stage


class DealContext:
	"""What the criteria look at, loaded once per deal."""

	def __init__(self, deal):
		self.deal = deal
		self.notes = discovery.find(deal.name)
		self.tasks = frappe.get_all(
			"CRM Task",
			filters={"reference_doctype": "CRM Deal", "reference_docname": deal.name},
			fields=["title", "status", "due_date", *(_task_type_field())],
		)

	def has_task(self, types):
		return any(t.get("task_type") in types and t.status != "Canceled" for t in self.tasks)

	def demo_held(self):
		"""A Demo task that is done, or whose time has passed."""
		return any(
			t.get("task_type") == "Demo"
			and t.status != "Canceled"
			and (t.status == "Done" or (t.due_date and get_datetime(t.due_date) < now_datetime()))
			for t in self.tasks
		)

	def proposal_sent(self):
		name = self.deal.get("proposal_quotation")
		return bool(name) and frappe.db.get_value("Quotation", name, "docstatus") == 1


def _task_type_field():
	return ["task_type"] if frappe.get_meta("CRM Task").has_field("task_type") else []


def _criterion(label, action, check):
	return SimpleNamespace(label=label, action=action, check=check)


CRITERIA = {
	"Meeting to Book": [
		_criterion("Primary contact on the deal", "Add the primary contact", lambda c: bool(c.deal.contacts)),
		_criterion(
			"Discovery meeting booked",
			"Book the discovery meeting",
			lambda c: bool(c.notes and c.notes.meeting_on) or c.has_task(("Meeting", "Demo")),
		),
	],
	"Discovery Done": [
		_criterion("Discovery notes complete", "Complete the discovery notes", lambda c: bool(c.notes) and not c.notes.unanswered()),
		_criterion(
			"Value estimated",
			"Estimate the implementation fee and hosting MRR",
			lambda c: bool(flt(c.deal.implementation_fee) or flt(c.deal.hosting_mrr)),
		),
	],
	"Demo / Process Audit": [
		_criterion("Demo or process audit held", "Hold the demo (send the booking link)", lambda c: c.demo_held()),
		_criterion("Decision maker known", "Find out who decides", lambda c: bool(c.notes and c.notes.decision_maker)),
	],
	"Proposal Sent": [
		_criterion("Proposal made", "Make the proposal from the deal", lambda c: bool(c.deal.get("proposal_quotation"))),
		_criterion("Proposal sent (quotation submitted)", "Submit and send the quotation", lambda c: c.proposal_sent()),
	],
	"Negotiation": [
		_criterion(
			"Discount within limit or approved",
			"Get the discount approval from a Sales Manager",
			lambda c: c.deal.get("discount_approval") not in ("Pending", "Rejected"),
		),
		_criterion("Expected close date set", "Set the expected close date", lambda c: bool(c.deal.expected_closure_date)),
	],
	"Ready to Close": [
		_criterion(
			"Discount within limit or approved",
			"Get the discount approval from a Sales Manager",
			lambda c: c.deal.get("discount_approval") not in ("Pending", "Rejected"),
		),
		_criterion("Organization on the deal", "Set the organization for the customer record", lambda c: bool(c.deal.organization)),
	],
	"Won": [
		_criterion("Customer in ERPNext", "Retry the hand-off", lambda c: bool(c.deal.get("erpnext_customer"))),
		_criterion("Implementation project", "Retry the hand-off", lambda c: bool(c.deal.get("won_project"))),
		_criterion(
			"Contract signed",
			"Get the contract signed and tick Signed on it",
			lambda c: bool(c.deal.get("contract")) and bool(frappe.db.get_value("Contract", c.deal.contract, "is_signed")),
		),
	],
	"Stalled": [
		_criterion("Follow-up date set", "Set a follow-up date", lambda c: bool(c.deal.get("follow_up_on"))),
	],
	"Lost": [
		_criterion("Lost reason recorded", "Record why it was lost", lambda c: bool(c.deal.lost_reason)),
		_criterion("Win-back reminder booked", "Book the win-back reminder", lambda c: bool(c.deal.get("winback_task"))),
	],
}


def evaluate(deal, context=None):
	"""Every stage's criteria with met flags, and the deal's next action."""
	context = context or DealContext(deal)
	stages = {
		stage: [{"label": c.label, "action": c.action, "met": bool(c.check(context))} for c in criteria]
		for stage, criteria in CRITERIA.items()
	}
	return {"stages": stages, "next_action": next_action(deal, stages.get(deal.status, []))}


def next_action(deal, current):
	gap = next((c for c in current if not c["met"]), None)
	if gap:
		return gap["action"]
	following = next_stage(deal.status)
	return _("Move to {0}").format(_(following)) if following else None
