from frappe.tests import IntegrationTestCase

from ob_revops.cycle.qualify import explain_mql
from ob_revops.tests.cycle_fixtures import make_lead, mql_lead


def check(result, key):
	return next(c for c in result["checks"] if c["key"] == key)


class TestMqlExplanation(IntegrationTestCase):
	def test_an_mql_shows_every_check_passing(self):
		result = explain_mql(mql_lead().name)
		self.assertTrue(result["mql"])
		self.assertTrue(all(c["ok"] for c in result["checks"]))
		self.assertEqual(result["handoff"]["sla"], "Pending")

	def test_a_cold_lead_is_held_back_by_intent(self):
		result = explain_mql(make_lead(icp_fit="A - Ideal", lead_temperature="Cold").name)
		self.assertFalse(result["mql"])
		self.assertTrue(check(result, "fit")["ok"])
		self.assertFalse(check(result, "intent")["ok"])

	def test_a_lead_without_a_fit_lists_the_data_the_icp_rules_need(self):
		lead = make_lead(lead_temperature="Hot", industry=None)
		lead.db_set("icp_fit", None)
		result = explain_mql(lead.name)
		self.assertFalse(check(result, "fit")["ok"])
		self.assertIn("industry", {m["fieldname"] for m in result["missing"]})

	def test_a_disqualified_lead_fails_the_stage_check(self):
		lead = make_lead(icp_fit="C - Weak", lead_temperature="Hot")
		lead.status = "Disqualified"
		lead.lost_reason = "Not ICP"
		lead.save(ignore_permissions=True)
		result = explain_mql(lead.name)
		self.assertFalse(check(result, "stage")["ok"])
		self.assertFalse(check(result, "fit")["ok"])
