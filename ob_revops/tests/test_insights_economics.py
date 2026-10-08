import frappe

from ob_revops.insights.economics import Economics
from ob_revops.tests.insights_fixtures import InsightsCase

SETTINGS = {
	"insights_tools_cost_monthly": 36500,
	"insights_monthly_churn": 2,
	"insights_gross_margin": 50,
	"insights_activity_types": "",
}


class EconomicsCase(InsightsCase):
	def setUp(self):
		super().setUp()
		old = {field: frappe.db.get_single_value("FCRM Settings", field) for field in SETTINGS}
		frappe.db.set_single_value("FCRM Settings", SETTINGS)
		self.addCleanup(frappe.db.set_single_value, "FCRM Settings", old)

	def won(self, closed, mrr=10000, fee=300000, source="Cold Call", **values):
		deal = self.deal(path=["Proposal Sent", "Won"], created="2030-12-01 10:00:00")
		frappe.db.set_value(
			"CRM Deal",
			deal.name,
			{"closed_date": closed, "hosting_mrr": mrr, "implementation_fee": fee, "source": source, **values},
			update_modified=False,
		)
		return deal


class TestEconomics(EconomicsCase):
	def test_new_customers_new_mrr_and_implementation_revenue(self):
		self.won("2031-01-10")
		self.won("2031-01-20", mrr=20000, fee=500000)
		self.won("2031-01-21", mrr=5000, fee=0, source="Existing Customer")
		self.won("2030-06-01", mrr=7000)

		result = Economics(self.scope(from_date="2031-01-01", to_date="2031-01-31")).build()

		self.assertEqual(result["new_customers"], 2)
		self.assertEqual(result["new_mrr"], 30000)
		self.assertEqual(result["expansion_mrr"], 5000)
		self.assertEqual(result["implementation_revenue"], 800000)
		# Run-rate of every won deal up to the end of the range, upsells included.
		self.assertEqual(result["arr"], 12 * (10000 + 20000 + 5000 + 7000))

	def test_cac_payback_and_ltv_from_settings(self):
		self.won("2031-02-10", mrr=10000)
		self.won("2031-02-20", mrr=10000)
		self.spend(self.campaign("Google Ads"), date="2031-02-05", spend=40000, spend_inr=40000)

		# February 2031 has 28 days: tools cost = 36,500 x 12 / 365 x 28 = 33,600.
		result = Economics(self.scope(from_date="2031-02-01", to_date="2031-02-28", owner=None)).build()

		self.assertEqual(result["paid_cac"], 20000)
		self.assertEqual(result["tools_cost"], 33600)
		self.assertEqual(result["blended_cac"], (40000 + 33600 + result["team_cost"]) / 2)
		# Payback: CAC / (MRR per customer x margin) = blended / 5,000.
		self.assertAlmostEqual(result["payback_months"], result["blended_cac"] / 5000, places=1)
		# LTV: 10,000 x 50% / 2% = 2,50,000.
		self.assertEqual(result["ltv"], 250000)
		self.assertAlmostEqual(result["ltv_to_cac"], 250000 / result["blended_cac"], places=1)

	def test_filtered_views_show_no_blended_cac(self):
		self.won("2031-03-10")

		result = Economics(self.scope(from_date="2031-03-01", to_date="2031-03-31")).build()

		self.assertIsNone(result["blended_cac"])
		self.assertTrue(result["notes"])

	def test_people_without_a_manager_role_see_nothing(self):
		rep = self.make_user(f"rep-{self.suffix}@example.com")
		frappe.set_user(rep)

		result = Economics(self.scope()).build()

		self.assertEqual(result, {"show_money": False})

	def test_team_cost_is_the_costing_frozen_on_submitted_timesheets(self):
		from ob_revops.tests.test_my_day import make_salesperson

		person = make_salesperson(self.suffix)
		activity = frappe.db.get_single_value("FCRM Settings", "crm_activity_type")
		employee = frappe.db.get_value("Employee", {"user_id": person}, ["name", "company"], as_dict=True)
		sheet = frappe.get_doc(
			doctype="Timesheet",
			employee=employee.name,
			company=employee.company,
			time_logs=[
				{"activity_type": activity, "from_time": "2031-04-02 10:00:00", "hours": 2, "costing_rate": 1000},
				{"activity_type": "Execution", "from_time": "2031-04-02 13:00:00", "hours": 3, "costing_rate": 1000},
			],
		)
		if not frappe.db.exists("Activity Type", "Execution"):
			frappe.get_doc(doctype="Activity Type", activity_type="Execution").insert(ignore_permissions=True)
		sheet.insert(ignore_permissions=True)
		sheet.submit()

		result = Economics(self.scope(from_date="2031-04-01", to_date="2031-04-30", owner=None)).build()

		self.assertEqual((result["team_hours"], result["team_cost"]), (2, 2000))
