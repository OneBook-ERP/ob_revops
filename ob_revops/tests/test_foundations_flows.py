import frappe
from frappe.automation_engine.api import trial_run
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ob_revops.foundations import flows
from ob_revops.tests.sales_fixtures import make_deal, make_lead

TITLES = (
	"Nurture - default",
	"Nurture - webinar follow-up",
	"Speed to lead",
	"Win back lost deals",
	"Overdue Nurture revisit",
)


def flow(title):
	return frappe.db.get_value(flows.FLOW, {"title": title})


def statuses(result):
	"""step_key -> status of a trial run, waits simulated and every write rolled back."""
	return {step["step_key"]: step["status"] for step in result["steps"]}


class TestStarterFlows(IntegrationTestCase):
	def setUp(self):
		if frappe.db.get_value("DocType", flows.FLOW, "module") != flows.FRAPPE_MODULE:
			self.skipTest("Automation Flow is not Frappe's on this site")
		frappe.set_user("Administrator")
		flows.ensure_starter_flows()

	def test_each_starter_flow_is_made_once(self):
		flows.ensure_starter_flows()
		for title in TITLES:
			self.assertEqual(frappe.db.count(flows.FLOW, {"title": title}), 1, title)

	def test_flows_that_email_customers_start_switched_off(self):
		self.assertFalse(frappe.db.get_value(flows.FLOW, flow("Nurture - default"), "enabled"))
		self.assertTrue(frappe.db.get_value(flows.FLOW, flow("Speed to lead"), "enabled"))

	def test_an_untouched_new_lead_alerts_its_owner(self):
		lead = make_lead(source="Google Ads", offer="Demo Request", lead_owner="Administrator")
		result = trial_run(flow("Speed to lead"), lead.name)
		self.assertEqual(result["branches"].get("2"), "If")
		self.assertEqual(statuses(result).get("s3"), "Success")

	def test_a_called_lead_is_left_alone(self):
		lead = make_lead(source="Google Ads", offer="Demo Request", lead_owner="Administrator")
		frappe.get_doc(
			{
				"doctype": "CRM Call Log",
				"id": frappe.generate_hash(length=10),
				"type": "Outgoing",
				"status": "Completed",
				"from": "+910000000001",
				"to": "+910000000002",
				"reference_doctype": "CRM Lead",
				"reference_docname": lead.name,
			}
		).insert(ignore_permissions=True)
		result = trial_run(flow("Speed to lead"), lead.name)
		self.assertEqual(result["branches"].get("2"), "Else")
		self.assertNotIn("s3", {key for key, status in statuses(result).items() if status == "Success"})

	def test_a_lost_deal_books_and_links_a_win_back_task(self):
		deal = make_deal()
		frappe.db.set_value("CRM Deal", deal.name, {"status": "Lost", "lost_reason": "Pricing"})
		result = trial_run(flow("Win back lost deals"), deal.name)
		self.assertEqual(result["status"], "Success", result.get("error_summary"))
		self.assertEqual(statuses(result), {"s1": "Success", "s2": "Success"})

	def test_an_overdue_nurture_lead_is_flagged_to_its_owner(self):
		lead = make_lead(status="Nurture", revisit_on=add_days(today(), -1), lead_owner="Administrator")
		result = trial_run(flow("Overdue Nurture revisit"), lead.name)
		self.assertEqual(result["status"], "Success", result.get("error_summary"))
