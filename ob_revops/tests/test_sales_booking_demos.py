from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_datetime, now_datetime

from ob_revops.sales import bookings, demos
from ob_revops.tests.sales_fixtures import make_user
from ob_revops.tests.test_sales_booking_book import BookingCase, visitor


class DemosCase(BookingCase):
	def setUp(self):
		super().setUp()
		patcher = patch("frappe.sendmail")
		self.sendmail = patcher.start()
		self.addCleanup(patcher.stop)
		self.booking = bookings.book(self.type.name, self.slot, visitor())
		self.week = (self.slot.date() - timedelta(days=self.slot.weekday()), self.slot.date() + timedelta(days=6))

	def names(self, **kwargs):
		return [row["name"] for row in demos.get_bookings(*map(str, self.week), **kwargs)]


class TestWhoSeesWhat(DemosCase):
	def test_a_sales_user_sees_only_bookings_they_attend(self):
		frappe.set_user(self.helper)
		self.assertIn(self.booking.name, self.names())
		stranger = make_user("demo-stranger", "Sales User")
		frappe.set_user(stranger)
		self.assertNotIn(self.booking.name, self.names())
		with self.assertRaises(frappe.PermissionError):
			demos.act(self.booking.name, "cancel")

	def test_a_manager_sees_all(self):
		frappe.set_user(make_user("demo-manager", "Sales Manager"))
		self.assertIn(self.booking.name, self.names())

	def test_rows_carry_what_the_page_shows(self):
		(row,) = [r for r in demos.get_bookings(*map(str, self.week)) if r["name"] == self.booking.name]
		self.assertEqual(row["title"], self.type.title)
		self.assertEqual(row["company"], self.booking.visitor_company)
		self.assertEqual(row["route"], f"/crm/leads/{self.booking.reference_name}")
		self.assertEqual(sorted(a["user"] for a in row["attendees"]), sorted([self.host, self.helper]))

	def test_a_host_filter_narrows_the_week(self):
		self.assertIn(self.booking.name, self.names(host=self.host))
		self.assertNotIn(self.booking.name, self.names(host=self.helper))


class TestBuckets(DemosCase):
	def bucket(self, name):
		return [row["name"] for row in demos.get_bookings(view="list", bucket=name)]

	def test_list_buckets_split_by_time_and_status(self):
		self.assertIn(self.booking.name, self.bucket("upcoming"))
		self.assertNotIn(self.booking.name, self.bucket("past"))
		past = add_days(now_datetime(), -2)
		self.booking.db_set({"starts_on": past, "ends_on": past})
		self.assertIn(self.booking.name, self.bucket("past"))
		self.assertNotIn(self.booking.name, self.bucket("upcoming"))
		bookings.cancel(self.booking.name, by="host")
		self.assertIn(self.booking.name, self.bucket("cancelled"))
		self.assertNotIn(self.booking.name, self.bucket("past"))

	def test_today_lists_todays_meetings(self):
		soon = now_datetime() + timedelta(hours=1)
		self.booking.db_set({"starts_on": soon, "ends_on": soon})
		self.assertIn(self.booking.name, self.bucket("today"))


class TestActions(DemosCase):
	def test_act_dispatches_and_checks_permission(self):
		frappe.set_user(self.host)
		later = self.slot + timedelta(hours=4)
		demos.act(self.booking.name, "reschedule", start=str(later))
		self.assertEqual(get_datetime(frappe.db.get_value("Booking", self.booking.name, "starts_on")), later)
		demos.act(self.booking.name, "add_person", user=make_user("demo-extra", "Sales User"))
		self.assertEqual(len(frappe.get_doc("Booking", self.booking.name).attendees), 3)
		demos.act(self.booking.name, "cancel", reason="Client asked")
		self.assertEqual(frappe.db.get_value("Booking", self.booking.name, "status"), "Cancelled")

	def test_send_reschedule_link_emails_the_visitor(self):
		self.sendmail.reset_mock()
		demos.act(self.booking.name, "send_reschedule_link")
		(mail,) = [c.kwargs for c in self.sendmail.call_args_list]
		self.assertEqual(mail["recipients"], [self.booking.visitor_email])
		self.assertIn(self.booking.manage_token, mail["message"])

	def test_an_unknown_action_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			demos.act(self.booking.name, "explode")
