import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ob_revops.cycle.measure import get_campaign_metrics, get_optimise_signals, spend_by_campaign
from ob_revops.tests.cycle_fixtures import make_campaign, make_lead, mql_lead, with_spend


class TestCampaignMetrics(IntegrationTestCase):
	def test_cost_per_lead_and_per_mql_come_from_spend_and_the_campaigns_leads(self):
		campaign = make_campaign(target_cpl=1500, target_leads=10, target_mqls=4)
		for _ in range(3):
			make_lead(campaign=campaign.name)
		mql_lead(campaign=campaign.name)
		with with_spend({campaign.name: 8000}):
			(row,) = get_campaign_metrics(campaigns=[campaign.name])
		self.assertEqual((row["leads"], row["mqls"], row["spend"]), (4, 1, 8000))
		self.assertEqual(row["cpl"], 2000)
		self.assertEqual(row["cost_per_mql"], 8000)
		self.assertTrue(row["over_target_cpl"])

	def test_a_campaign_without_leads_has_no_cost_per_lead_rather_than_infinity(self):
		campaign = make_campaign(target_cpl=1000)
		with with_spend({campaign.name: 5000}):
			(row,) = get_campaign_metrics(campaigns=[campaign.name])
		self.assertIsNone(row["cpl"])
		self.assertFalse(row["over_target_cpl"])

	def test_partner_leads_stay_out_of_the_funnel_numbers(self):
		if not frappe.get_meta("CRM Lead").has_field("custom_lead_type"):
			self.skipTest("custom_lead_type exists on atom only")
		campaign = make_campaign()
		make_lead(campaign=campaign.name, custom_lead_type="Partner")
		with with_spend({}):
			(row,) = get_campaign_metrics(campaigns=[campaign.name])
		self.assertEqual(row["leads"], 0)

	def test_campaigns_over_target_cpl_are_flagged_for_optimising(self):
		over = make_campaign(target_cpl=1000)
		under = make_campaign(target_cpl=5000)
		for campaign in (over, under):
			make_lead(campaign=campaign.name)
		with with_spend({over.name: 3000, under.name: 3000}):
			flagged = {row["campaign"] for row in get_optimise_signals()}
		self.assertIn(over.name, flagged)
		self.assertNotIn(under.name, flagged)

	def test_spend_reads_nothing_until_ad_spend_daily_exists(self):
		if frappe.db.table_exists("Ad Spend Daily"):
			self.skipTest("Ad Spend Daily exists; covered by the marketing area")
		self.assertEqual(spend_by_campaign(["anything"]), {})

	def test_spend_is_summed_in_inr_from_ad_spend_daily(self):
		if not frappe.db.table_exists("Ad Spend Daily"):
			self.skipTest("Ad Spend Daily is the marketing area's and not built yet")
		campaign = make_campaign()
		for day, spend, spend_inr in ((today(), 100, 8300), (add_days(today(), -1), 2000, 0)):
			frappe.get_doc(
				{
					"doctype": "Ad Spend Daily",
					"date": day,
					"platform": "Google Ads",
					"campaign": campaign.name,
					"platform_campaign_id": campaign.name,
					"spend": spend,
					"spend_inr": spend_inr,
				}
			).insert(ignore_permissions=True)
		# A row not yet converted to INR counts at its own spend.
		self.assertEqual(spend_by_campaign([campaign.name]), {campaign.name: 10300})
