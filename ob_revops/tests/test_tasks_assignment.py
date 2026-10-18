import frappe

from ob_revops.tasks.assignment import DEFAULT_RULE, ensure_default_rules, lead_condition
from ob_revops.tests.test_tasks_outcomes import TasksCase


class TestLeadRouting(TasksCase):
	def test_condition_reads_like_crms_own_rule_builder(self):
		python, conditions = lead_condition(sources=["Google Ads", "Meta Ads"], territories=["India"])
		self.assertEqual(python, '(source and source in ["Google Ads", "Meta Ads"]) and territory == "India"')
		self.assertEqual(conditions, [["source", "in", ["Google Ads", "Meta Ads"]], "and", ["territory", "==", "India"]])

	def test_setup_leaves_a_switched_off_inbound_rule_to_fill_in(self):
		ensure_default_rules()
		rule = frappe.get_doc("Assignment Rule", DEFAULT_RULE)
		self.assertTrue(rule.disabled)
		self.assertIn("Google Ads", rule.assign_condition)
		self.assertNotIn("Cold Call", rule.assign_condition)
