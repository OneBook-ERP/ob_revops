import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from ob_revops.sales import board, deal_view, discovery
from ob_revops.tests.sales_fixtures import make_deal, make_lead, make_user, move, set_settings

COMPLETE = {
	"current_system": "Tally",
	"users_count": 12,
	"mod_stock": 1,
	"pain_points": "Stock never matches",
	"go_live_by": "2027-04-01",
	"budget_band": "₹2L – ₹5L",
}


class TestDiscovery(IntegrationTestCase):
	def test_discovery_notes_are_kept_one_per_deal(self):
		deal = make_deal()
		discovery.save_discovery(deal.name, {"current_system": "Tally"})
		discovery.save_discovery(deal.name, {"users_count": 8})
		notes = discovery.get_discovery(deal.name)
		self.assertEqual((notes["current_system"], notes["users_count"]), ("Tally", 8))
		self.assertEqual(frappe.db.count("Deal Discovery", {"deal": deal.name}), 1)
		self.assertIn("Budget", notes["unanswered"])

	def test_complete_notes_move_a_meeting_to_book_deal_to_discovery_done(self):
		deal = make_deal()
		discovery.save_discovery(deal.name, {"current_system": "Tally"})
		self.assertEqual(frappe.db.get_value("CRM Deal", deal.name, "status"), "Meeting to Book")
		discovery.save_discovery(deal.name, COMPLETE)
		self.assertEqual(frappe.db.get_value("CRM Deal", deal.name, "status"), "Discovery Done")


class TestSalesCycleBoard(IntegrationTestCase):
	def test_time_in_stage_counts_from_entering_the_current_stage(self):
		deal = move(make_deal(), "Discovery Done")
		entered = add_days(now_datetime(), -6)
		frappe.db.set_value("CRM Status Change Log", deal.status_change_log[-1].name, "from_date", entered)
		card = board.deal_card(frappe.get_doc("CRM Deal", deal.name))
		self.assertEqual(card["days_in_stage"], 6)

	def test_the_next_action_is_the_first_unmet_exit_criterion(self):
		deal = move(make_deal(), "Discovery Done")
		card = board.deal_card(frappe.get_doc("CRM Deal", deal.name))
		self.assertEqual(card["next_action"], "Complete the discovery notes")
		discovery.save_discovery(deal.name, COMPLETE)
		frappe.db.set_value("CRM Deal", deal.name, "implementation_fee", 100000)
		card = board.deal_card(frappe.get_doc("CRM Deal", deal.name))
		self.assertEqual(card["next_action"], "Move to Demo / Process Audit")

	def test_a_pending_discount_is_the_next_action_in_negotiation(self):
		deal = move(make_deal(), "Negotiation")
		frappe.db.set_value("CRM Deal", deal.name, {"discount_approval": "Pending", "proposal_discount": 20})
		card = board.deal_card(frappe.get_doc("CRM Deal", deal.name))
		self.assertIn("approval", card["next_action"].lower())

	def test_the_board_groups_open_deals_by_stage_and_lists_unresponsive_leads(self):
		set_settings(max_contact_attempts=5)
		deal = move(make_deal(), "Proposal Sent")
		lead = make_lead(status="Attempting Contact")
		frappe.db.set_value("CRM Lead", lead.name, "contact_attempts", 5)
		data = board.get_board(scope="all")
		stage = next(s for s in data["stages"] if s["status"] == "Proposal Sent")
		self.assertIn(deal.name, [card["name"] for card in stage["deals"]])
		self.assertIn(lead.name, [row["name"] for row in data["unresponsive_leads"]])
		self.assertNotIn("Won", [s["status"] for s in data["stages"]])


class TestDealCycleView(IntegrationTestCase):
	def test_the_deal_view_carries_stage_checklist_and_next_action(self):
		deal = move(make_deal(implementation_fee=100000), "Proposal Sent")
		view = deal_view.get_deal_cycle(deal.name)
		self.assertEqual(view["deal"]["status"], "Proposal Sent")
		self.assertEqual(view["next_action"], "Make the proposal from the deal")
		self.assertIn("Proposal Sent", view["checklist"])
		self.assertEqual(view["pipeline"][-1], "Won")

	def test_money_hidden_by_field_permissions_stays_hidden(self):
		if not frappe.get_meta("CRM Deal").get_field("implementation_fee").permlevel:
			self.skipTest("The value split is not on a permlevel on this site")
		deal = make_deal(implementation_fee=100000)
		user = make_user("viewer", "Sales User")
		frappe.share.add("CRM Deal", deal.name, user, read=1)
		frappe.set_user(user)
		try:
			view = deal_view.get_deal_cycle(deal.name)
			card = board.deal_card(frappe.get_doc("CRM Deal", deal.name))
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(view["deal"].get("implementation_fee"))
		self.assertFalse(card.get("implementation_fee"))
