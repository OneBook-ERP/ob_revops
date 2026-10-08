from ob_revops.insights.quality import Quality
from ob_revops.tests.insights_fixtures import InsightsCase


class TestQuality(InsightsCase):
	def test_unattributed_missing_fit_and_duplicates(self):
		self.lead(source="Unattributed", mobile_no="+91 98400 11111", email="A@x.example.com")
		self.lead(source="Cold Call", mobile_no="098400-11111", icp_fit="B - Good")
		self.lead(source="Cold Call", email="a@x.example.com", icp_fit="A - Ideal")
		self.lead(source="Cold Call", mobile_no="12345", icp_fit="C - Weak")

		result = Quality(self.scope()).build()

		self.assertEqual(result["total"], 4)
		self.assertEqual((result["unattributed"]["count"], result["unattributed"]["pct"]), (1, 0.25))
		self.assertEqual(result["missing_icp_fit"]["count"], 1)
		self.assertEqual(result["duplicates"]["mobile_groups"], 1)
		self.assertEqual(result["duplicates"]["email_groups"], 1)
		self.assertEqual(result["duplicates"]["leads"], 3)

	def test_leads_without_owner_are_counted_when_not_filtering_by_owner(self):
		campaign = self.campaign("Cold Call")
		self.lead(campaign=campaign, lead_owner=None)
		self.lead(campaign=campaign)

		result = Quality(self.scope(owner=None, campaign=campaign)).build()

		self.assertEqual(result["no_owner"]["count"], 1)
		self.assertEqual(len(result["no_owner"]["sample"]), 1)
