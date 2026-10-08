import frappe

from ob_revops.tasks.assignment import DEFAULT_RULE, ensure_default_rules, lead_condition, set_round_robin
from ob_revops.tests.test_tasks_outcomes import TasksCase, make_rep


class TestLeadRouting(TasksCase):
	def setUp(self):
		super().setUp()
		self.other = make_rep()
		self.manager = make_rep("mgr")
		frappe.get_doc("User", self.manager).add_roles("Sales Manager")

	def rule(self, **kwargs):
		name = f"Test routing {frappe.generate_hash(length=5)}"
		frappe.set_user(self.manager)
		try:
			set_round_robin(name, users=[self.rep, self.other], priority=100, **kwargs)
		finally:
			frappe.set_user("Administrator")
		self.addCleanup(frappe.delete_doc, "Assignment Rule", name, force=True, ignore_permissions=True)
		return name

	def unowned_lead(self, **values):
		return self.lead(lead_owner=None, **values)

	def owner(self, lead):
		return frappe.db.get_value("CRM Lead", lead.name, "lead_owner")

	def test_new_leads_from_a_source_go_round_robin(self):
		self.rule(sources=["Google Ads"])
		owners = [self.owner(self.unowned_lead(source="Google Ads", offer="Demo Request")) for _ in range(3)]
		self.assertEqual(owners, [self.rep, self.other, self.rep])

	def test_a_lead_from_another_source_is_left_alone(self):
		self.rule(sources=["Google Ads"])
		self.assertIsNone(self.owner(self.unowned_lead(source="Cold Call")))

	def test_routing_by_territory(self):
		if not frappe.db.exists("CRM Territory", "Denmark"):
			frappe.get_doc(doctype="CRM Territory", territory_name="Denmark").insert(ignore_permissions=True)
		self.rule(territories=["Denmark"])
		self.assertIn(self.owner(self.unowned_lead(territory="Denmark")), (self.rep, self.other))
		self.assertIsNone(self.owner(self.unowned_lead()))

	def test_a_lead_someone_already_owns_keeps_its_owner(self):
		self.rule(sources=["Cold Call"])
		self.assertEqual(self.owner(self.lead()), self.rep)

	def test_only_managers_set_routing(self):
		frappe.set_user(self.rep)
		with self.assertRaises(frappe.PermissionError):
			set_round_robin("Nope", users=[self.rep])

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
