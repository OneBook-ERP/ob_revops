from unittest.mock import MagicMock, patch

import frappe
from frappe.utils import add_to_date, get_datetime, now_datetime

from ob_revops.tests.test_tasks_outcomes import TasksCase

GOOGLE = "frappe.integrations.doctype.google_calendar.google_calendar.get_google_calendar_object"


def event_for(task):
	name = frappe.db.get_value("Event", {"reference_doctype": "CRM Task", "reference_docname": str(task.name)})
	return frappe.get_doc("Event", name) if name else None


class TestMeetingEvents(TasksCase):
	def meeting(self, **values):
		task = self.task(self.lead(), title="Demo with Acme", task_type="Demo", due_date="2026-11-02 11:00:00", **values)
		# CRM's assignment on insert touches the task; work on the stored version.
		task.reload()
		return task

	def test_a_demo_goes_on_the_assignees_calendar(self):
		event = event_for(self.meeting())
		self.assertEqual(event.owner, self.rep)
		self.assertEqual(get_datetime(event.starts_on), get_datetime("2026-11-02 11:00:00"))
		self.assertEqual(get_datetime(event.ends_on), get_datetime("2026-11-02 11:30:00"))
		self.assertEqual(event.event_category, "Meeting")

	def test_a_call_task_stays_off_the_calendar(self):
		self.assertIsNone(event_for(self.task(self.lead(), task_type="Call")))

	def test_moving_the_task_moves_the_event(self):
		task = self.meeting()
		task.due_date = "2026-11-03 15:00:00"
		task.save(ignore_permissions=True)
		self.assertEqual(get_datetime(event_for(task).starts_on), get_datetime("2026-11-03 15:00:00"))

	def test_moving_the_event_moves_the_task(self):
		task = self.meeting()
		event = event_for(task)
		event.starts_on = "2026-11-04 09:00:00"
		event.ends_on = "2026-11-04 09:30:00"
		event.save(ignore_permissions=True)
		self.assertEqual(get_datetime(frappe.db.get_value("CRM Task", task.name, "due_date")), get_datetime("2026-11-04 09:00:00"))

	def test_cancelling_the_task_cancels_the_event(self):
		task = self.meeting()
		task.status = "Canceled"
		task.save(ignore_permissions=True)
		self.assertEqual(event_for(task).status, "Cancelled")

	def test_deleting_the_task_removes_the_event(self):
		task = self.meeting()
		event = event_for(task).name
		frappe.delete_doc("CRM Task", task.name, ignore_permissions=True, force=True)
		self.assertFalse(frappe.db.exists("Event", event))


class TestGoogleCalendarSync(TasksCase):
	def setUp(self):
		super().setUp()
		calendar = frappe.get_doc(
			doctype="Google Calendar",
			enable=1,
			user=self.rep,
			calendar_name=f"Rep {frappe.generate_hash(length=4)}",
			google_calendar_id="rep-calendar@group.calendar.google.com",
			push_to_google_calendar=1,
			pull_from_google_calendar=1,
		)
		# No Google credentials exist here; the account is filed without asking Google.
		calendar.flags.ignore_validate = True
		calendar.insert(ignore_permissions=True)
		self.calendar = calendar
		self.service = MagicMock()
		events = self.service.events.return_value
		events.insert.return_value.execute.return_value = {"id": "g-event-1"}
		events.get.return_value.execute.return_value = {"id": "g-event-1"}
		events.update.return_value.execute.return_value = {"id": "g-event-1"}
		patcher = patch(GOOGLE, return_value=(self.service, calendar))
		patcher.start()
		self.addCleanup(patcher.stop)

	def test_a_demo_is_pushed_to_the_reps_google_calendar(self):
		task = self.task(self.lead(), title="Demo with Acme", task_type="Demo", due_date=add_to_date(now_datetime(), days=2))
		event = event_for(task)
		self.assertTrue(event.sync_with_google_calendar)
		self.assertEqual(event.google_calendar, self.calendar.name)
		self.assertEqual(event.google_calendar_event_id, "g-event-1")
		body = self.service.events.return_value.insert.call_args.kwargs["body"]
		self.assertEqual(body["summary"], "Demo with Acme")

	def test_a_change_made_in_google_reaches_the_task(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import update_event_in_calendar

		task = self.task(self.lead(), title="Demo", task_type="Demo", due_date="2026-11-02 11:00:00")
		update_event_in_calendar(
			self.calendar,
			{
				"id": "g-event-1",
				"summary": "Demo",
				"start": {"dateTime": "2026-11-05T16:00:00+05:30"},
				"end": {"dateTime": "2026-11-05T16:30:00+05:30"},
			},
		)
		self.assertEqual(get_datetime(frappe.db.get_value("CRM Task", task.name, "due_date")).day, 5)

	def test_google_refusing_never_blocks_saving_the_task(self):
		self.service.events.return_value.insert.return_value.execute.side_effect = RuntimeError("quota")
		task = self.task(self.lead(), title="Demo", task_type="Demo", due_date=add_to_date(now_datetime(), days=2))
		self.assertTrue(frappe.db.exists("CRM Task", task.name))
		self.assertIsNone(event_for(task))
