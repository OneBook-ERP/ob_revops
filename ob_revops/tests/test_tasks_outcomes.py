import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from ob_revops.tasks.outcomes import complete_task, create_next_step, needs_next_step


def make_rep(prefix="rep"):
	email = f"{prefix}-{frappe.generate_hash(length=6)}@example.com"
	user = frappe.get_doc(doctype="User", email=email, first_name="Rep", send_welcome_email=0).insert(
		ignore_permissions=True
	)
	user.add_roles("Sales User")
	return email


class TasksCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.rep = make_rep()

	def tearDown(self):
		frappe.set_user("Administrator")

	def lead(self, **values):
		return frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Lead",
				"last_name": frappe.generate_hash(length=5),
				"lead_owner": self.rep,
				"source": "Cold Call",
				**values,
			}
		).insert(ignore_permissions=True)

	def task(self, reference=None, **values):
		doc = {
			"doctype": "CRM Task",
			"title": "Call them",
			"status": "Todo",
			"assigned_to": self.rep,
			"due_date": add_to_date(now_datetime(), hours=2),
			**values,
		}
		if reference is not None:
			doc.update(reference_doctype=reference.doctype, reference_docname=reference.name)
		return frappe.get_doc(doc).insert(ignore_permissions=True)


class TestOutcomes(TasksCase):
	def test_connected_call_moves_a_new_lead_to_connected(self):
		lead = self.lead()
		task = self.task(lead, task_type="Call")
		complete_task(task.name, "Connected")
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "status"), "Connected")

	def test_no_answer_moves_a_new_lead_to_attempting_contact(self):
		lead = self.lead()
		complete_task(self.task(lead).name, "No Answer")
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "status"), "Attempting Contact")

	def test_an_outcome_never_moves_a_lead_backwards(self):
		lead = self.lead(status="Connected")
		complete_task(self.task(lead).name, "No Answer")
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "status"), "Connected")

	def test_closing_from_crm_status_dropdown_files_outcome_done(self):
		task = self.task(self.lead())
		frappe.db.set_value("CRM Task", task.name, "status", "Todo")
		task.reload()
		task.status = "Done"
		task.save(ignore_permissions=True)
		self.assertEqual(task.outcome, "Done")

	def test_a_logged_call_with_an_outcome_moves_the_lead(self):
		lead = self.lead()
		frappe.get_doc(
			doctype="CRM Call Log",
			id=frappe.generate_hash(length=10),
			type="Outgoing",
			status="Completed",
			telephony_medium="Manual",
			to="9999999999",
			**{"from": "8888888888"},
			call_outcome="Connected",
			reference_doctype="CRM Lead",
			reference_docname=lead.name,
		).insert(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "status"), "Connected")


class TestNextStep(TasksCase):
	def test_closing_the_last_open_task_asks_for_a_next_step(self):
		lead = self.lead()
		result = complete_task(self.task(lead).name, "Call Back")
		self.assertTrue(result["next_step_needed"])

	def test_naming_the_next_step_books_it_on_the_same_lead(self):
		lead = self.lead()
		result = complete_task(self.task(lead).name, "Connected", next_title="Send proposal", next_type="Proposal")
		next_task = frappe.get_doc("CRM Task", result["next_task"])
		self.assertEqual((next_task.reference_docname, next_task.task_type, next_task.assigned_to), (lead.name, "Proposal", self.rep))
		self.assertFalse(result["next_step_needed"])

	def test_a_lead_with_another_open_task_does_not_need_one(self):
		lead = self.lead()
		self.task(lead, title="Already planned")
		self.assertFalse(complete_task(self.task(lead).name, "No Answer")["next_step_needed"])

	def test_a_disqualified_lead_needs_no_next_step(self):
		lead = self.lead()
		frappe.db.set_value("CRM Lead", lead.name, "status", "Disqualified")
		self.assertFalse(needs_next_step("CRM Lead", lead.name))

	def test_next_step_rejects_an_unknown_type(self):
		with self.assertRaises(frappe.ValidationError):
			create_next_step("CRM Lead", self.lead().name, "Do a thing", task_type="Smoke Signal")


class TestMeetingNotes(TasksCase):
	def test_a_finished_demo_leaves_a_notes_template_on_the_lead(self):
		lead = self.lead()
		task = self.task(lead, title="Product demo", task_type="Demo")
		complete_task(task.name, "Done")
		notes = frappe.get_all(
			"FCRM Note", filters={"reference_docname": lead.name}, fields=["title", "content"]
		)
		self.assertEqual(len(notes), 1)
		self.assertIn("Product demo", notes[0].title)
		self.assertIn("What we agreed", notes[0].content)

	def test_a_call_leaves_no_notes(self):
		lead = self.lead()
		complete_task(self.task(lead, task_type="Call").name, "Connected")
		self.assertFalse(frappe.db.exists("FCRM Note", {"reference_docname": lead.name}))
