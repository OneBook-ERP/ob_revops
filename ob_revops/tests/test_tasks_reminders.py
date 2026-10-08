from datetime import datetime
from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime, today

from ob_revops.tasks.reminders import digest_for, send_morning_digest, send_overdue_alerts
from ob_revops.tasks.speed_to_lead import alert_untouched_leads
from ob_revops.tests.test_tasks_outcomes import TasksCase, make_rep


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


class TestSpeedToLead(RemindersCase):
	def setUp(self):
		super().setUp()
		self.manager = make_rep("mgr")
		frappe.get_doc("User", self.manager).add_roles("Sales Manager")

	def inbound_lead(self, minutes_ago=30, **values):
		lead = self.lead(source="Google Ads", offer="Demo Request", **values)
		frappe.db.set_value("CRM Lead", lead.name, "creation", add_to_date(now_datetime(), minutes=-minutes_ago))
		return lead

	def test_an_untouched_inbound_lead_alerts_owner_and_manager_once(self):
		lead = self.inbound_lead()
		alert_untouched_leads()
		alert_untouched_leads()
		self.assertEqual(len(notifications(self.rep, reference_name=lead.name, type="Automation")), 1)
		self.assertEqual(len(notifications(self.manager, reference_name=lead.name, type="Automation")), 1)

	def test_a_lead_younger_than_the_window_is_left_alone(self):
		lead = self.inbound_lead(minutes_ago=5)
		alert_untouched_leads()
		self.assertFalse(notifications(self.rep, reference_name=lead.name, type="Automation"))

	def test_a_called_lead_is_touched(self):
		lead = self.inbound_lead()
		frappe.get_doc(
			doctype="FCRM Note", title="Spoke", reference_doctype="CRM Lead", reference_docname=lead.name
		).insert(ignore_permissions=True)
		alert_untouched_leads()
		self.assertFalse(notifications(self.rep, reference_name=lead.name, type="Automation"))

	def test_outbound_leads_are_not_timed(self):
		lead = self.lead()
		frappe.db.set_value("CRM Lead", lead.name, "creation", add_to_date(now_datetime(), minutes=-30))
		alert_untouched_leads()
		self.assertFalse(notifications(self.rep, reference_name=lead.name, type="Automation"))

	def test_the_sales_hierarchy_manager_is_preferred(self):
		boss = make_rep("boss")
		boss_node = frappe.get_doc(doctype="CRM Sales Hierarchy", user=boss, is_group=1).insert(ignore_permissions=True)
		frappe.get_doc(doctype="CRM Sales Hierarchy", user=self.rep, reports_to=boss_node.name).insert(ignore_permissions=True)
		lead = self.inbound_lead()
		alert_untouched_leads()
		self.assertTrue(notifications(boss, reference_name=lead.name, type="Automation"))
		self.assertFalse(notifications(self.manager, reference_name=lead.name, type="Automation"))
