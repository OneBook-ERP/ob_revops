from datetime import datetime
from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime, today

from ob_revops.tasks.reminders import digest_for, send_morning_digest, send_overdue_alerts
from ob_revops.tests.test_tasks_outcomes import TasksCase


def notifications(user, **filters):
	return frappe.get_all("CRM Notification", filters={"to_user": user, **filters}, pluck="name")


def mute_email(user):
	if not frappe.db.exists("Notification Settings", user):
		frappe.get_doc(doctype="Notification Settings", name=user).insert(ignore_permissions=True)
	frappe.db.set_value("Notification Settings", user, "enable_email_notifications", 0)


class RemindersCase(TasksCase):
	"""Test sites have no outgoing email account, so mail is caught here instead."""

	def setUp(self):
		super().setUp()
		patcher = patch("frappe.sendmail")
		self.sendmail = patcher.start()
		self.addCleanup(patcher.stop)

	def emails_to(self, user):
		return [call for call in self.sendmail.call_args_list if call.kwargs.get("recipients") == [user]]


class TestOverdueAlerts(RemindersCase):
	def overdue_task(self, lead=None):
		task = self.task(lead or self.lead())
		frappe.db.set_value("CRM Task", task.name, "due_date", add_to_date(now_datetime(), hours=-3))
		return task

	def test_an_overdue_task_alerts_its_assignee_once(self):
		task = self.overdue_task()
		send_overdue_alerts()
		send_overdue_alerts()
		self.assertEqual(len(notifications(self.rep, type="Task", notification_type_doc=str(task.name))), 1)
		self.assertTrue(self.emails_to(self.rep))

	def test_a_task_not_yet_due_is_left_alone(self):
		task = self.task(self.lead())
		send_overdue_alerts()
		self.assertFalse(notifications(self.rep, type="Task", notification_type_doc=str(task.name)))

	def test_moving_the_due_date_rearms_the_alert(self):
		task = self.overdue_task()
		send_overdue_alerts()
		task.reload()
		task.due_date = add_to_date(now_datetime(), hours=-1)
		task.save(ignore_permissions=True)
		self.assertIsNone(task.overdue_alerted_on)

	def test_muted_email_still_gets_the_crm_notification(self):
		mute_email(self.rep)
		task = self.overdue_task()
		send_overdue_alerts()
		self.assertTrue(notifications(self.rep, type="Task", notification_type_doc=str(task.name)))
		self.assertFalse(self.emails_to(self.rep))


class TestMorningDigest(RemindersCase):
	def test_digest_lists_overdue_and_due_today(self):
		lead = self.lead()
		late = self.task(lead, title="Late call")
		frappe.db.set_value("CRM Task", late.name, "due_date", add_to_date(now_datetime(), days=-2))
		self.task(lead, title="Today's call", due_date=f"{today()} 23:00:00")
		digest = digest_for(self.rep, today())
		self.assertEqual([row["title"] for row in digest["overdue"]], ["Late call"])
		self.assertEqual([row["title"] for row in digest["due_today"]], ["Today's call"])

	def test_digest_goes_out_once_at_the_digest_hour(self):
		self.task(self.lead(), due_date=f"{today()} 23:00:00")
		frappe.cache.delete_value(f"ob_revops:digest:{today()}")
		at_eight = datetime.combine(frappe.utils.getdate(today()), datetime.min.time()).replace(hour=8)
		send_morning_digest(add_to_date(at_eight, hours=-1))
		self.assertFalse(self.emails_to(self.rep))
		send_morning_digest(at_eight)
		send_morning_digest(at_eight)
		self.assertEqual(len(self.emails_to(self.rep)), 1)
		frappe.cache.delete_value(f"ob_revops:digest:{today()}")

	def test_muted_people_get_no_digest(self):
		mute_email(self.rep)
		self.task(self.lead(), due_date=f"{today()} 23:00:00")
		frappe.cache.delete_value(f"ob_revops:digest:{today()}")
		at_eight = datetime.combine(frappe.utils.getdate(today()), datetime.min.time()).replace(hour=8)
		send_morning_digest(at_eight)
		self.assertFalse(self.emails_to(self.rep))
		frappe.cache.delete_value(f"ob_revops:digest:{today()}")
