import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, now_datetime

from ob_revops.marketing import nurture


def unique():
	return frappe.generate_hash(length=6)


def outgoing_account():
	"""Emails only queue under tests; CRM still refuses to queue without an outgoing account."""
	if frappe.db.exists("Email Account", {"default_outgoing": 1}):
		return
	account = frappe.get_doc(
		{"doctype": "Email Account", "email_account_name": "Nurture Test", "email_id": "nurture-test@example.com", "enable_outgoing": 1, "default_outgoing": 1, "smtp_server": "localhost", "no_smtp_authentication": 1}
	)
	account.flags.ignore_validate = True
	account.insert(ignore_permissions=True)


class NurtureCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		outgoing_account()
		frappe.db.delete("Nurture Enrollment")
		frappe.db.delete("Nurture Sequence")
		self.template = f"Nurture mail {unique()}"
		frappe.get_doc(
			{"doctype": "Email Template", "name": self.template, "subject": "Still thinking about {{ offer }}, {{ first_name }}?", "response": "Hi {{ first_name }}, a short note.", "offer": "Process Audit", "lead_status": "Nurture"}
		).insert()
		self.wa = f"Nurture WA {unique()}"
		frappe.get_doc({"doctype": "WhatsApp Follow-up Template", "template_name": self.wa, "message": "Hi {{ first_name }}, can we help?"}).insert()
		self.sequence = frappe.get_doc(
			{
				"doctype": "Nurture Sequence",
				"sequence_name": f"Audit nurture {unique()}",
				"lead_status": "Nurture",
				"offer": "Process Audit",
				"steps": [
					{"day": 0, "channel": "Email", "email_template": self.template},
					{"day": 3, "channel": "WhatsApp", "whatsapp_template": self.wa},
				],
			}
		).insert()

	def lead(self, offer="Process Audit", **values):
		return frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Nita",
				"email": f"nita-{unique()}@example.com",
				"mobile_no": "9876512345",
				"source": "Website - Search",
				"offer": offer,
				"lead_owner": "Administrator",
				**values,
			}
		).insert()

	def to_nurture(self, lead):
		lead.status = "Nurture"
		lead.save()
		return frappe.get_all("Nurture Enrollment", filters={"lead": lead.name}, fields=["name", "status", "next_step", "next_run_on"])

	def run_due(self, at=None):
		nurture.run_due(now=at or add_to_date(now_datetime(), minutes=1))


class TestEnrollment(NurtureCase):
	def test_a_lead_entering_nurture_with_the_sequences_offer_is_enrolled(self):
		enrollments = self.to_nurture(self.lead())
		self.assertEqual(len(enrollments), 1)
		self.assertEqual(enrollments[0].status, "Active")

	def test_a_lead_with_another_offer_is_not_enrolled(self):
		self.assertEqual(self.to_nurture(self.lead(offer="Free Trial")), [])

	def test_leaving_nurture_stops_the_sequence(self):
		lead = self.lead()
		self.to_nurture(lead)
		lead.status = "Connected"
		lead.save()
		self.assertEqual(frappe.db.get_value("Nurture Enrollment", {"lead": lead.name}, "status"), "Stopped")


class TestSending(NurtureCase):
	def test_due_email_step_is_sent_from_the_template_and_the_next_step_scheduled(self):
		lead = self.lead()
		self.to_nurture(lead)
		self.run_due()
		subject = frappe.db.get_value("Communication", {"reference_doctype": "CRM Lead", "reference_name": lead.name, "sent_or_received": "Sent"}, "subject")
		self.assertEqual(subject, "Still thinking about Process Audit, Nita?")
		enrollment = frappe.get_all("Nurture Enrollment", filters={"lead": lead.name}, fields=["next_step", "next_run_on", "status"])[0]
		self.assertEqual(enrollment.next_step, 1)
		self.assertEqual(enrollment.next_run_on.date(), add_days(now_datetime(), 3).date())

	def test_whatsapp_step_without_a_whatsapp_app_becomes_a_task_for_the_owner(self):
		lead = self.lead()
		self.to_nurture(lead)
		self.run_due()
		self.run_due(at=add_days(now_datetime(), 4))
		task = frappe.get_all("CRM Task", filters={"reference_doctype": "CRM Lead", "reference_docname": lead.name}, fields=["assigned_to", "description", "title"])[0]
		self.assertEqual(task.assigned_to, "Administrator")
		self.assertIn("https://wa.me/919876512345", task.description)
		self.assertIn("Hi Nita, can we help?", task.description)
		self.assertEqual(frappe.db.get_value("Nurture Enrollment", {"lead": lead.name}, "status"), "Completed")

	def test_steps_not_yet_due_wait(self):
		lead = self.lead()
		self.to_nurture(lead)
		self.run_due()
		self.run_due()
		self.assertFalse(frappe.db.exists("CRM Task", {"reference_docname": lead.name}))

	def test_a_reply_stops_the_sequence(self):
		lead = self.lead()
		self.to_nurture(lead)
		frappe.get_doc(
			{"doctype": "Communication", "communication_type": "Communication", "communication_medium": "Email", "sent_or_received": "Received", "subject": "Re: hello", "content": "Call me", "sender": lead.email, "reference_doctype": "CRM Lead", "reference_name": lead.name}
		).insert(ignore_permissions=True)
		enrollment = frappe.get_all("Nurture Enrollment", filters={"lead": lead.name}, fields=["status", "stopped_reason"])[0]
		self.assertEqual(enrollment.status, "Stopped")
		self.assertIn("replied", enrollment.stopped_reason.lower())


class TestTemplates(NurtureCase):
	def test_templates_are_suggested_by_offer_and_stage(self):
		lead = self.lead()
		lead.status = "Nurture"
		lead.save()
		names = [t["name"] for t in nurture.templates_for(lead.name)["email"]]
		self.assertIn(self.template, names)


class TestNurtureAdmin(NurtureCase):
	def test_setup_lists_sequences_with_their_enrolment_counts(self):
		lead = self.lead()
		self.to_nurture(lead)
		row = next(s for s in nurture.get_setup()["sequences"] if s["name"] == self.sequence.name)
		self.assertEqual(row["active"], 1)
		self.assertEqual(len(row["steps"]), 2)

	def test_saving_a_sequence_replaces_its_steps(self):
		nurture.save_sequence({"sequence_name": self.sequence.name, "lead_status": "Nurture", "offer": "", "enabled": 1, "steps": [{"day": 1, "channel": "Email", "email_template": self.template}]}, name=self.sequence.name)
		doc = frappe.get_doc("Nurture Sequence", self.sequence.name)
		self.assertEqual([(s.day, s.channel) for s in doc.steps], [(1, "Email")])
		self.assertFalse(doc.offer)

	def test_an_email_template_can_be_tagged_with_offer_and_stage(self):
		name = nurture.save_email_template({"name": f"Tagged {unique()}", "subject": "Hi", "response": "Body", "offer": "Free Trial", "lead_status": "Nurture"})
		self.assertEqual(frappe.db.get_value("Email Template", name, ["offer", "lead_status", "reference_doctype"]), ("Free Trial", "Nurture", "CRM Lead"))
