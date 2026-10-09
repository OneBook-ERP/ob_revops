import os

import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.marketing import organic, spend

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "marketing")


def fixture_text(name):
	with open(os.path.join(FIXTURES, name)) as handle:
		return handle.read()


def ensure_rate(currency, rate, date="2026-09-30"):
	for name in (currency, "INR"):
		if not frappe.db.exists("Currency", name):
			frappe.get_doc({"doctype": "Currency", "currency_name": name, "enabled": 1}).insert(ignore_permissions=True)
	if not frappe.db.exists("Currency Exchange", {"from_currency": currency, "to_currency": "INR", "date": date}):
		frappe.get_doc(
			{"doctype": "Currency Exchange", "date": date, "from_currency": currency, "to_currency": "INR", "exchange_rate": rate, "for_buying": 1, "for_selling": 1}
		).insert(ignore_permissions=True)


class SpendCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Ad Spend Daily")
		frappe.db.delete("Organic Metric Daily")


class TestAdSpendDaily(SpendCase):
	def test_spend_in_another_currency_is_converted_to_inr_at_that_days_rate(self):
		ensure_rate("USD", 83.5)
		row = spend.upsert_spend({"date": "2026-10-07", "platform": "Meta Ads", "platform_campaign_id": "c1", "spend": 10, "currency": "USD"})
		self.assertAlmostEqual(frappe.db.get_value("Ad Spend Daily", row, "spend_inr"), 835.0)

	def test_inr_spend_needs_no_rate(self):
		row = spend.upsert_spend({"date": "2026-10-07", "platform": "Google Ads", "platform_campaign_id": "c1", "spend": 500})
		self.assertEqual(frappe.db.get_value("Ad Spend Daily", row, ["currency", "spend_inr"]), ("INR", 500))

	def test_an_inr_amount_given_with_the_row_is_kept_until_the_spend_changes(self):
		doc = frappe.get_doc({"doctype": "Ad Spend Daily", "date": "2026-10-07", "platform": "Meta Ads", "platform_campaign_id": "given", "spend": 100, "currency": "INR", "spend_inr": 8300}).insert()
		self.assertEqual(doc.spend_inr, 8300)
		doc.spend = 200
		doc.save()
		self.assertEqual(doc.spend_inr, 200)

	def test_a_missing_rate_is_an_error_not_a_zero(self):
		for name in ("XTS",):
			if not frappe.db.exists("Currency", name):
				frappe.get_doc({"doctype": "Currency", "currency_name": name, "enabled": 1}).insert(ignore_permissions=True)
		with self.assertRaises(spend.MissingRate):
			spend.upsert_spend({"date": "2026-10-07", "platform": "Meta Ads", "platform_campaign_id": "c1", "spend": 10, "currency": "XTS"})

	def test_the_same_day_and_ad_is_updated_not_duplicated(self):
		key = {"date": "2026-10-07", "platform": "Google Ads", "platform_campaign_id": "c9", "ad_group": "g", "ad": ""}
		first = spend.upsert_spend({**key, "spend": 100, "clicks": 3})
		second = spend.upsert_spend({**key, "spend": 120, "clicks": 4})
		self.assertEqual(first, second)
		self.assertEqual(frappe.db.count("Ad Spend Daily", {"platform_campaign_id": "c9"}), 1)
		self.assertEqual(frappe.db.get_value("Ad Spend Daily", first, "clicks"), 4)

	def test_a_second_row_with_the_same_key_is_refused(self):
		values = {"doctype": "Ad Spend Daily", "date": "2026-10-07", "platform": "Google Ads", "platform_campaign_id": "dup", "spend": 1}
		frappe.get_doc(values).insert()
		with self.assertRaises(frappe.UniqueValidationError):
			frappe.get_doc(values).insert()

	def test_platform_campaign_is_linked_to_the_crm_campaign_by_name(self):
		name = "Search - ERPNext India"
		if not frappe.db.exists("UTM Campaign", name):
			frappe.get_doc({"doctype": "UTM Campaign", "__newname": name}).insert()
		row = spend.upsert_spend({"date": "2026-10-07", "platform": "Google Ads", "platform_campaign_id": "111", "platform_campaign_name": name, "spend": 1})
		self.assertEqual(frappe.db.get_value("Ad Spend Daily", row, "campaign"), name)


class TestSpendCsv(SpendCase):
	def test_google_ads_export_skips_title_and_total_rows_and_reads_indian_numbers(self):
		result = spend.import_spend_csv(fixture_text("google_ads_export.csv"), "Google Ads")
		self.assertEqual(result["imported"], 2)
		rows = frappe.get_all("Ad Spend Daily", fields=["date", "spend", "impressions", "platform_leads", "ad_group"], order_by="date asc")
		self.assertEqual(str(rows[0].date), "2026-10-06")
		self.assertEqual(rows[0].spend, 3612.5)
		self.assertEqual(rows[0].impressions, 1250)
		self.assertEqual(rows[0].platform_leads, 2)
		self.assertEqual(rows[0].ad_group, "Manufacturing ERP")

	def test_meta_export_takes_the_currency_from_the_spend_header(self):
		ensure_rate("USD", 83.5)
		result = spend.import_spend_csv(fixture_text("meta_export.csv"), "Meta Ads")
		self.assertEqual(result["imported"], 2)
		row = frappe.get_all("Ad Spend Daily", filters={"ad": "Video A"}, fields=["currency", "spend", "spend_inr", "clicks", "platform_leads"])[0]
		self.assertEqual(row.currency, "USD")
		self.assertAlmostEqual(row.spend_inr, 12.40 * 83.5, places=2)
		self.assertEqual(row.platform_leads, 3)

	def test_linkedin_export_reads_us_dates(self):
		ensure_rate("EUR", 92.0)
		spend.import_spend_csv(fixture_text("linkedin_export.csv"), "LinkedIn Ads")
		row = frappe.get_all("Ad Spend Daily", fields=["date", "currency", "platform_campaign_name"])[0]
		self.assertEqual(str(row.date), "2026-10-07")
		self.assertEqual(row.currency, "EUR")
		self.assertEqual(row.platform_campaign_name, "ABM DK - CFOs")

	def test_reimporting_the_same_export_changes_nothing(self):
		spend.import_spend_csv(fixture_text("google_ads_export.csv"), "Google Ads")
		spend.import_spend_csv(fixture_text("google_ads_export.csv"), "Google Ads")
		self.assertEqual(frappe.db.count("Ad Spend Daily"), 2)

	def test_rows_that_cannot_convert_are_reported_and_the_rest_imported(self):
		text = "Day,Campaign name,Campaign ID,Amount spent (XTS)\n2026-10-07,X,9,5\n"
		for name in ("XTS",):
			if not frappe.db.exists("Currency", name):
				frappe.get_doc({"doctype": "Currency", "currency_name": name, "enabled": 1}).insert(ignore_permissions=True)
		result = spend.import_spend_csv(text, "Meta Ads")
		self.assertEqual(result["imported"], 0)
		self.assertIn("XTS", result["errors"][0]["error"])


class TestOrganicMetric(SpendCase):
	def test_the_same_metric_is_updated_not_duplicated(self):
		key = dict(date="2026-10-07", platform="GA4", entity_type="channel_group", entity="Organic Search", metric="sessions")
		organic.upsert_metric(**key, value=10)
		organic.upsert_metric(**key, value=12)
		self.assertEqual(frappe.get_all("Organic Metric Daily", pluck="value"), [12])
