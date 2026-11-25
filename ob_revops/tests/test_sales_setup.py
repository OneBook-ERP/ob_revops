from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.sales import setup


class TestSalesSetup(IntegrationTestCase):
	def test_a_failing_step_does_not_stop_the_steps_after_it(self):
		name = "OB RevOps Sales Cycle (CRM Lead)"
		frappe.delete_doc("CRM Form Script", name, ignore_permissions=True, force=True)
		def ensure_bridge_fields():
			raise RuntimeError("bridge broke")

		with patch.object(setup, "ensure_bridge_fields", ensure_bridge_fields):
			failed = setup.after_migrate()
		self.assertEqual(failed, ["ensure_bridge_fields"])
		self.assertTrue(frappe.db.exists("CRM Form Script", name))

	def test_the_lead_script_no_longer_logs_attempts_by_hand(self):
		setup.ensure_form_scripts()
		script = frappe.db.get_value("CRM Form Script", "OB RevOps Sales Cycle (CRM Lead)", "script")
		self.assertNotIn("log_attempt", script)
		self.assertIn("get_booking_link", script)
		self.assertIn("can_create", script)
