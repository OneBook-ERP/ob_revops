import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.sales import cadence
from ob_revops.tests.sales_fixtures import make_lead, set_settings


def log_call(lead, call_type="Outgoing"):
	return frappe.get_doc(
		doctype="CRM Call Log",
		id=frappe.generate_hash(length=10),
		**{"from": "+919800000001", "to": "+919800000002"},
		type=call_type,
		status="No Answer" if call_type == "Outgoing" else "Completed",
		telephony_medium="Manual",
		reference_doctype="CRM Lead",
		reference_docname=lead.name,
	).insert(ignore_permissions=True)


class TestCallCadence(IntegrationTestCase):
	def setUp(self):
		set_settings(max_contact_attempts=5)

	def test_an_outgoing_call_on_a_lead_counts_as_an_attempt(self):
		lead = make_lead(status="Attempting Contact")
		log_call(lead)
		log_call(lead)
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "contact_attempts"), 2)

	def test_an_incoming_call_is_not_an_attempt(self):
		lead = make_lead(status="Attempting Contact")
		log_call(lead, call_type="Incoming")
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "contact_attempts"), 0)

	def test_a_logged_attempt_moves_a_new_lead_to_attempting_contact(self):
		lead = make_lead()
		cadence.log_attempt(lead.name)
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "status"), "Attempting Contact")

	def test_a_done_call_task_counts_once(self):
		if not frappe.get_meta("CRM Task").has_field("task_type"):
			self.skipTest("CRM Task.task_type comes from the tasks area")
		lead = make_lead(status="Attempting Contact")
		task = frappe.get_doc(
			doctype="CRM Task",
			title="Call",
			task_type="Call",
			reference_doctype="CRM Lead",
			reference_docname=lead.name,
			status="Todo",
		).insert(ignore_permissions=True)
		task.status = "Done"
		task.save(ignore_permissions=True)
		task.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "contact_attempts"), 1)

	def test_a_call_task_closed_after_its_logged_call_is_one_attempt(self):
		if not frappe.get_meta("CRM Task").has_field("task_type"):
			self.skipTest("CRM Task.task_type comes from the tasks area")
		lead = make_lead(status="Attempting Contact")
		task = frappe.get_doc(
			doctype="CRM Task",
			title="Call",
			task_type="Call",
			reference_doctype="CRM Lead",
			reference_docname=lead.name,
			status="Todo",
		).insert(ignore_permissions=True)
		log_call(lead)
		task.status = "Done"
		task.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "contact_attempts"), 1)

	def test_past_the_limit_unresponsive_is_suggested_not_applied(self):
		lead = make_lead(status="Attempting Contact")
		for _ in range(5):
			cadence.log_attempt(lead.name)
		lead.reload()
		self.assertEqual(lead.status, "Attempting Contact")
		self.assertTrue(cadence.suggests_unresponsive(lead))
		self.assertIn(lead.name, [row.name for row in cadence.unresponsive_leads()])

	def test_a_connected_lead_is_never_suggested(self):
		lead = make_lead(status="Connected")
		for _ in range(6):
			cadence.log_attempt(lead.name)
		lead.reload()
		self.assertFalse(cadence.suggests_unresponsive(lead))

	def test_disqualifying_as_unresponsive_sets_the_reason(self):
		lead = make_lead(status="Attempting Contact")
		cadence.disqualify_unresponsive(lead.name)
		self.assertEqual(
			frappe.db.get_value("CRM Lead", lead.name, ["status", "lost_reason"]),
			("Disqualified", "Unresponsive"),
		)
