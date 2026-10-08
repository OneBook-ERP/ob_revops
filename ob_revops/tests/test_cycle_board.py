import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.cycle.board import get_cycle_board
from ob_revops.cycle.handoff import get_handoff_queue
from ob_revops.tests.cycle_fixtures import make_campaign, make_lead, mql_lead, with_spend


def row_for(board, campaign):
	return next(row for row in board["campaigns"] if row["campaign"] == campaign)


class TestCycleBoard(IntegrationTestCase):
	def test_a_campaign_without_targets_is_still_in_plan(self):
		campaign = make_campaign()
		with with_spend({}):
			row = row_for(get_cycle_board(), campaign.name)
		self.assertEqual(row["stage"], "Plan")
		self.assertEqual(row["stages"]["plan"]["state"], "todo")

	def test_a_running_campaign_with_mqls_sits_at_hand_off_with_numbers_against_targets(self):
		campaign = make_campaign(
			budget=30000, target_leads=10, target_mqls=2, target_cpl=1000, brief="<p>Real brief</p>", campaign_status="Live"
		)
		frappe.db.set_value("Task", {"context_record": campaign.name}, "status", "Completed")
		make_lead(campaign=campaign.name)
		mql_lead(campaign=campaign.name)
		with with_spend({campaign.name: 1000}):
			row = row_for(get_cycle_board(), campaign.name)
		self.assertEqual(row["stage"], "Hand-off")
		self.assertEqual(row["stages"]["capture"]["value"], 2)
		self.assertEqual(row["stages"]["capture"]["target"], 10)
		self.assertEqual(row["stages"]["qualify"]["value"], 1)
		self.assertEqual(row["stages"]["handoff"]["pending"], 1)

	def test_done_campaigns_leave_the_board(self):
		campaign = make_campaign(campaign_status="Done")
		with with_spend({}):
			names = {row["campaign"] for row in get_cycle_board()["campaigns"]}
		self.assertNotIn(campaign.name, names)

	def test_the_hand_off_queue_lists_pending_mqls(self):
		lead = mql_lead()
		self.assertIn(lead.name, {row["name"] for row in get_handoff_queue()})
