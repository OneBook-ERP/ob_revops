import json

import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.tasks.setup import FORM_SCRIPT, after_migrate


def layout_fields(name):
	layout = json.loads(frappe.db.get_value("CRM Fields Layout", name, "layout"))
	sections = [s for tab in layout for s in tab.get("sections", [tab])]
	return [field for s in sections for column in s.get("columns", []) for field in column.get("fields", [])]


class TestCrmTaskScreens(IntegrationTestCase):
	def setUp(self):
		after_migrate()

	def test_task_modal_shows_type_and_outcome(self):
		fields = layout_fields("CRM Task-Quick Entry")
		self.assertIn("task_type", fields)
		self.assertIn("outcome", fields)

	def test_call_log_modal_shows_outcome(self):
		self.assertIn("call_outcome", layout_fields("CRM Call Log-Quick Entry"))

	def test_setup_adds_each_field_once(self):
		after_migrate()
		self.assertEqual(layout_fields("CRM Task-Quick Entry").count("task_type"), 1)

	def test_task_form_script_asks_for_outcome_and_next_step(self):
		script = frappe.get_doc("CRM Form Script", FORM_SCRIPT)
		self.assertEqual((script.dt, script.view, script.enabled), ("CRM Task", "Form", 1))
		self.assertIn("class CRMTask", script.script)
		self.assertIn("ob_revops.tasks.outcomes.create_next_step", script.script)
