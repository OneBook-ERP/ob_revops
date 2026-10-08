import frappe

from ob_revops.insights.api import get, options
from ob_revops.tests.insights_fixtures import InsightsCase


class TestInsightsApi(InsightsCase):
	def test_every_tab_answers_for_a_manager(self):
		self.mql_lead()
		frappe.set_user(self.owner)

		for tab in ("marketing", "funnel", "sales", "economics", "activity", "quality"):
			result = get(tab, from_date="2026-07-01", to_date="2026-07-31", owner=self.owner)
			self.assertEqual((result["tab"], result["scope"]["owner"]), (tab, self.owner))

	def test_people_without_crm_access_are_refused(self):
		outsider = frappe.get_doc(
			doctype="User", email=f"out-{self.suffix}@example.com", first_name="Out", send_welcome_email=0
		).insert(ignore_permissions=True)
		frappe.set_user(outsider.name)

		with self.assertRaises(frappe.PermissionError):
			get("marketing")
		with self.assertRaises(frappe.PermissionError):
			options()

	def test_unknown_tab_is_an_error(self):
		with self.assertRaises(frappe.ValidationError):
			get("nonsense")

	def test_options_list_cohort_months_and_owners(self):
		self.lead()
		frappe.set_user(self.owner)

		result = options()

		self.assertTrue(result["show_money"])
		self.assertIn(self.owner, [o["name"] for o in result["owners"]])
		self.assertIn("2026-07", result["months"])

	def test_a_sales_user_gets_every_tab_without_money(self):
		rep = self.make_user(f"rep-{self.suffix}@example.com")
		self.mql_lead(lead_owner=rep)
		frappe.set_user(rep)

		for tab in ("marketing", "funnel", "sales", "economics", "activity", "quality"):
			result = get(tab, from_date="2026-07-01", to_date="2026-07-31")
			self.assertFalse(result["show_money"], tab)
