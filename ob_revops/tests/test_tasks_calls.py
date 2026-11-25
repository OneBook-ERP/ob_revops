from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, get_datetime, getdate, now_datetime

from ob_revops.tasks import calls
from ob_revops.tests.test_my_day import MyDayCase


class CallCase(MyDayCase):
	def call(self, lead=None, user=None, call_type="Outgoing", status="Completed", start=None, seconds=300, **values):
		start = get_datetime(start or add_to_date(now_datetime(), hours=-2))
		user = user or self.user
		people = {"caller": user} if call_type == "Outgoing" else {"receiver": user}
		return frappe.get_doc(
			doctype="CRM Call Log",
			id=frappe.generate_hash(length=10),
			**{"from": "+919800000001", "to": "+919800000002"},
			type=call_type,
			status=status,
			telephony_medium="Manual",
			start_time=start,
			end_time=add_to_date(start, seconds=seconds) if seconds else None,
			duration=seconds,
			reference_doctype="CRM Lead" if lead else None,
			reference_docname=lead.name if lead else None,
			**people,
			**values,
		).insert(ignore_permissions=True)

	def blocks(self, call_log):
		return frappe.get_all(
			"OB Time Entry",
			filters={"reference_doctype": "CRM Call Log", "reference_name": call_log.name},
			fields=["user", "from_time", "to_time", "title", "reference_url"],
		)

	def open_tasks(self, lead):
		return frappe.get_all(
			"CRM Task",
			filters={"reference_doctype": "CRM Lead", "reference_docname": lead.name, "status": ["not in", ("Done", "Canceled")]},
			fields=["title", "task_type", "assigned_to", "due_date"],
		)


class TestCallBlocks(CallCase):
	def test_a_logged_call_takes_its_time_on_the_callers_day(self):
		lead = self.lead()
		log = self.call(lead)
		(block,) = self.blocks(log)
		self.assertEqual(block.user, self.user)
		self.assertEqual(get_datetime(block.from_time), get_datetime(log.start_time))
		self.assertEqual(get_datetime(block.to_time), get_datetime(log.end_time))
		self.assertIn(lead.first_name, block.title)
		self.assertEqual(block.reference_url, f"/crm/leads/{lead.name}")

	def test_an_incoming_call_goes_on_the_receivers_day(self):
		log = self.call(self.lead(), call_type="Incoming")
		self.assertEqual([b.user for b in self.blocks(log)], [self.user])

	def test_an_unanswered_call_still_takes_the_minimum_time(self):
		log = self.call(self.lead(), status="No Answer", seconds=0)
		(block,) = self.blocks(log)
		minutes = (get_datetime(block.to_time) - get_datetime(block.from_time)).total_seconds() / 60
		self.assertEqual(minutes, calls.MIN_MINUTES)

	def test_a_call_makes_one_block_however_often_it_is_saved(self):
		log = self.call(self.lead())
		log.reload()
		log.note = None
		log.save(ignore_permissions=True)
		self.assertEqual(len(self.blocks(log)), 1)

	def test_a_telephony_call_books_its_time_once_it_ends(self):
		lead = self.lead()
		log = self.call(lead, status="Ringing", seconds=0)
		self.assertEqual(self.blocks(log), [])
		log.reload()
		log.status = "Completed"
		log.end_time = add_to_date(log.start_time, minutes=7)
		log.save(ignore_permissions=True)
		(block,) = self.blocks(log)
		self.assertEqual(get_datetime(block.to_time), get_datetime(log.end_time))

	def test_a_call_by_someone_without_an_employee_is_left_off_my_day(self):
		outsider = frappe.get_doc(
			doctype="User", email=f"no-emp-{self.suffix}@example.com", first_name="Outsider", send_welcome_email=0
		).insert(ignore_permissions=True)
		log = self.call(self.lead(), user=outsider.name)
		self.assertEqual(self.blocks(log), [])

	def test_a_call_on_a_submitted_day_does_not_fail_and_books_nothing(self):
		lead = self.lead()
		with patch("ob_revops.tasks.calls.day_is_open", return_value=False):
			log = self.call(lead)
		self.assertEqual(self.blocks(log), [])
		self.assertTrue(frappe.db.exists("CRM Call Log", log.name))

	def test_the_block_shows_on_my_day_with_a_link_to_the_lead(self):
		lead = self.lead()
		log = self.call(lead, start=add_to_date(now_datetime(), minutes=-30))
		blocks = self.day(str(getdate(log.start_time)))["blocks"]
		(block,) = [b for b in blocks if b.reference_name == log.name]
		self.assertEqual(block.route, f"/crm/leads/{lead.name}")


class TestCallBack(CallCase):
	def test_an_unanswered_call_books_a_call_back(self):
		lead = self.lead()
		log = self.call(lead, status="No Answer", seconds=0)
		(task,) = self.open_tasks(lead)
		self.assertEqual(task.task_type, "Call")
		self.assertEqual(task.assigned_to, self.user)
		self.assertGreater(getdate(task.due_date), getdate(log.start_time))

	def test_the_call_back_lands_on_a_working_day(self):
		saturday = "2026-11-28 11:00:00"
		self.call(lead := self.lead(), status="Busy", seconds=0, start=saturday)
		(task,) = self.open_tasks(lead)
		days = calls.working_days()
		self.assertLess(getdate(task.due_date).weekday(), days)

	def test_an_answered_call_books_no_call_back(self):
		lead = self.lead()
		self.call(lead)
		self.assertEqual(self.open_tasks(lead), [])

	def test_a_call_back_outcome_books_a_call_back(self):
		lead = self.lead()
		self.call(lead, call_outcome="Call Back")
		self.assertEqual(len(self.open_tasks(lead)), 1)

	def test_no_call_back_when_the_lead_already_has_an_open_task(self):
		lead = self.lead()
		frappe.get_doc(
			doctype="CRM Task", title="Send deck", status="Todo", assigned_to=self.user,
			reference_doctype="CRM Lead", reference_docname=lead.name,
		).insert(ignore_permissions=True)
		self.call(lead, status="No Answer", seconds=0)
		self.assertEqual([t.title for t in self.open_tasks(lead)], ["Send deck"])

	def test_repeated_missed_calls_book_one_call_back(self):
		lead = self.lead()
		self.call(lead, status="No Answer", seconds=0)
		self.call(lead, status="No Answer", seconds=0)
		self.assertEqual(len(self.open_tasks(lead)), 1)
