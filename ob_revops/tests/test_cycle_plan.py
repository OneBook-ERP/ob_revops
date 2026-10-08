from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ob_revops.cycle.plan import alert_campaigns, get_campaign_plan, pacing, save_campaign_plan
from ob_revops.tests.cycle_fixtures import make_campaign, make_user, with_spend

OWNER = "cycle.marketer@example.com"


def thirty_day_campaign(**values):
	# Day 10 of 30 today, so a third of the budget is the expected spend.
	return make_campaign(start_date=add_days(today(), -9), end_date=add_days(today(), 20), budget=30000, **values)


class TestCampaignPlan(IntegrationTestCase):
	def test_a_new_campaign_starts_with_the_brief_template(self):
		campaign = make_campaign()
		for heading in ("Brief", "Audience", "Offer", "Channels", "Timeline"):
			self.assertIn(heading, campaign.brief)

	def test_a_brief_given_at_creation_is_kept(self):
		self.assertEqual(make_campaign(brief="<p>Ours</p>").brief, "<p>Ours</p>")

	def test_pacing_compares_spend_with_the_budget_share_of_days_elapsed(self):
		campaign = thirty_day_campaign()
		self.assertEqual(pacing(campaign, 10000)["status"], "On pace")
		self.assertEqual(pacing(campaign, 20000)["status"], "Over pace")
		self.assertEqual(pacing(campaign, 2000)["status"], "Under pace")
		self.assertEqual(pacing(campaign, 10000)["expected_to_date"], 10000)

	def test_pacing_needs_a_budget_and_dates(self):
		self.assertEqual(pacing(make_campaign(budget=0), 500)["status"], "No budget")

	def test_off_pace_campaigns_alert_their_owner(self):
		make_user(OWNER)
		campaign = thirty_day_campaign()
		with with_spend({campaign.name: 25000}), patch(
			"ob_revops.cycle.plan.live_campaigns", return_value=[campaign.name]
		), patch("ob_revops.cycle.plan.campaign_recipients", return_value=[OWNER]):
			alert_campaigns()
		subjects = frappe.get_all(
			"Notification Log", filters={"for_user": OWNER, "document_name": campaign.name}, pluck="subject"
		)
		self.assertTrue(any("over pace" in s.lower() for s in subjects))

	def test_the_plan_saves_targets_and_reports_them_against_actuals(self):
		campaign = thirty_day_campaign()
		save_campaign_plan(campaign.name, {"target_leads": 40, "target_mqls": 10, "target_cpl": 750, "audience": "CFOs"})
		with with_spend({campaign.name: 9000}):
			plan = get_campaign_plan(campaign.name)
		self.assertEqual(plan["campaign"]["target_leads"], 40)
		self.assertEqual(plan["campaign"]["audience"], "CFOs")
		self.assertEqual(plan["pacing"]["status"], "On pace")
		self.assertEqual(plan["metrics"]["spend"], 9000)

	def test_the_plan_refuses_fields_it_does_not_own(self):
		with self.assertRaises(frappe.ValidationError):
			save_campaign_plan(make_campaign().name, {"budget": 1})
