import frappe

from ob_revops.insights.marketing import Marketing
from ob_revops.tests.insights_fixtures import InsightsCase


def row(rows, key, value):
	return next(r for r in rows if r[key] == value)


class TestMarketing(InsightsCase):
	def test_leads_and_mqls_are_counted_per_channel(self):
		self.lead(source="Cold Call")
		self.mql_lead(source="Cold Call")
		self.lead(source="Customer Referral")

		result = Marketing(self.scope()).build()

		cold = row(result["by_channel"], "channel", "Cold Call")
		self.assertEqual((cold["leads"], cold["mqls"]), (2, 1))
		self.assertEqual(cold["channel_group"], "Outbound")
		self.assertEqual(result["totals"]["leads"], 3)

	def test_leads_outside_the_date_range_are_left_out(self):
		self.lead(created="2025-11-02 10:00:00")
		self.lead(created="2026-07-02 10:00:00")

		result = Marketing(self.scope(from_date="2026-07-01", to_date="2026-07-31")).build()

		self.assertEqual(result["totals"]["leads"], 1)

	def test_cohort_month_overrides_the_date_range(self):
		self.lead(created="2026-06-30 23:00:00")
		self.lead(created="2026-07-01 00:30:00")

		result = Marketing(self.scope(cohort="2026-07")).build()

		self.assertEqual(result["totals"]["leads"], 1)

	def test_partner_leads_stay_out_of_client_numbers(self):
		if not frappe.get_meta("CRM Lead").has_field("custom_lead_type"):
			self.skipTest("custom_lead_type exists on atom only")
		self.lead(custom_lead_type="Partner")
		self.lead()

		self.assertEqual(Marketing(self.scope()).build()["totals"]["leads"], 1)

	def test_offer_performance_gives_mql_rate_per_offer(self):
		self.mql_lead(source="Website - Direct", offer="Demo Request")
		self.lead(source="Website - Direct", offer="Demo Request", icp_fit="C - Weak", lead_temperature="Cold")
		self.lead(source="Website - Direct", offer="Content Download")

		offers = Marketing(self.scope()).build()["offers"]

		demo = row(offers, "offer", "Demo Request")
		self.assertEqual((demo["leads"], demo["mqls"], demo["mql_rate"]), (2, 1, 0.5))

	def test_cpl_and_cost_per_mql_come_from_spend_on_the_campaign(self):
		campaign = self.campaign("Google Ads")
		self.spend(campaign, spend=3000, spend_inr=3000, impressions=10000, clicks=200)
		# Billed in USD: the marketing area converts it at the Currency Exchange rate.
		if not frappe.db.exists("Currency Exchange", {"from_currency": "USD", "to_currency": "INR", "date": "2026-07-01"}):
			frappe.get_doc(
				doctype="Currency Exchange", date="2026-07-01", from_currency="USD", to_currency="INR", exchange_rate=80
			).insert(ignore_permissions=True)
		self.spend(campaign, date="2026-07-06", spend=50, currency="USD", impressions=0, clicks=0)
		self.mql_lead(source="Google Ads", campaign=campaign)
		self.lead(source="Google Ads", campaign=campaign)

		result = Marketing(self.scope(campaign=campaign, owner=None)).build()

		self.assertEqual(result["totals"]["spend"], 7000)
		self.assertEqual(result["totals"]["cpl"], 3500)
		self.assertEqual(result["totals"]["cost_per_mql"], 7000)
		camp = row(result["by_campaign"], "campaign", campaign)
		self.assertEqual((camp["leads"], camp["spend"], camp["cpl"]), (2, 7000, 3500))
		google = row(result["platforms"], "platform", "Google Ads")
		self.assertEqual((google["ctr"], google["cpc"], google["cpm"]), (0.02, 35, 700))

	def test_owner_filter_drops_spend_because_spend_has_no_owner(self):
		campaign = self.campaign("Google Ads")
		self.spend(campaign, spend=3000, spend_inr=3000)
		self.lead(source="Google Ads", campaign=campaign)

		result = Marketing(self.scope(campaign=campaign)).build()

		self.assertIsNone(result["totals"]["spend"])
		self.assertTrue(result["notes"])

	def test_money_is_hidden_from_people_without_a_manager_role(self):
		rep = self.make_user(f"rep-{self.suffix}@example.com")
		self.lead()
		frappe.set_user(rep)

		result = Marketing(self.scope()).build()

		self.assertFalse(result["show_money"])
		self.assertNotIn("spend", result["totals"])
		self.assertTrue(all("spend" not in r for r in result["by_channel"]))

	def test_without_the_spend_table_the_tab_still_answers(self):
		from unittest.mock import patch

		from ob_revops.insights import data

		real = data.has_table
		self.lead()
		with patch.object(data, "has_table", lambda doctype: doctype != "Ad Spend Daily" and real(doctype)):
			result = Marketing(self.scope(owner=None, campaign=self.campaign())).build()

		self.assertFalse(result["has_spend_data"])
		self.assertIsNone(result["platforms"])
		self.assertTrue(result["notes"])
