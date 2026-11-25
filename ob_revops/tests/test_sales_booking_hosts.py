import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from ob_revops.sales.hosts import choose_host
from ob_revops.tests.booking_fixtures import make_host, make_type
from ob_revops.tests.test_sales_booking_availability import at, block, next_weekday, set_hours


def past_booking(meeting, host, days_ago=1, status="Held"):
	start = add_days(now_datetime(), -days_ago)
	return frappe.get_doc(
		doctype="Booking",
		meeting_type=meeting.name,
		starts_on=start,
		ends_on=start,
		host=host,
		status=status,
		visitor_email="past@example.com",
	).insert(ignore_permissions=True)


class TestChooseHost(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.a, self.b = make_host(), make_host()
		for user in (self.a, self.b):
			set_hours(user, [("Mon", "10:00", "18:00")])
		self.monday = next_weekday(0)
		self.slot = at(self.monday, "11:00")

	def test_one_person_is_always_that_host(self):
		meeting = make_type(hosts=[self.b], host_mode="One person")
		self.assertEqual(choose_host(meeting, self.slot), self.b)

	def test_group_takes_the_first_free_host_in_order(self):
		meeting = make_type(hosts=[self.a, self.b], host_mode="Group")
		self.assertEqual(choose_host(meeting, self.slot), self.a)
		block(self.a, self.slot, at(self.monday, "11:30"))
		self.assertEqual(choose_host(meeting, self.slot), self.b)

	def test_nobody_free_means_no_host(self):
		meeting = make_type(hosts=[self.a], host_mode="Group")
		block(self.a, self.slot, at(self.monday, "11:30"))
		self.assertIsNone(choose_host(meeting, self.slot))

	def test_round_robin_takes_the_host_with_fewest_recent_bookings(self):
		meeting = make_type(hosts=[self.a, self.b], host_mode="Round robin")
		past_booking(meeting, self.a, 2)
		past_booking(meeting, self.a, 3)
		past_booking(meeting, self.b, 4)
		self.assertEqual(choose_host(meeting, self.slot), self.b)

	def test_old_and_cancelled_bookings_do_not_count(self):
		meeting = make_type(hosts=[self.a, self.b], host_mode="Round robin")
		past_booking(meeting, self.a, 40)
		past_booking(meeting, self.a, 2, status="Cancelled")
		past_booking(meeting, self.b, 2)
		self.assertEqual(choose_host(meeting, self.slot), self.a)

	def test_round_robin_tie_goes_to_least_recently_booked(self):
		meeting = make_type(hosts=[self.a, self.b], host_mode="Round robin")
		past_booking(meeting, self.a, 1)
		past_booking(meeting, self.b, 5)
		# One each in 30 days: b was booked longer ago, so it's b's turn.
		self.assertEqual(choose_host(meeting, self.slot), self.b)

	def test_existing_owner_presents_when_a_free_host(self):
		meeting = make_type(hosts=[self.a, self.b], host_mode="Round robin")
		past_booking(meeting, self.b, 1)
		self.assertEqual(choose_host(meeting, self.slot, existing_owner=self.b), self.b)

	def test_existing_owner_not_a_host_falls_back_to_the_mode(self):
		meeting = make_type(hosts=[self.a], host_mode="Round robin")
		self.assertEqual(choose_host(meeting, self.slot, existing_owner=make_host()), self.a)

	def test_existing_owner_who_is_busy_falls_back_to_the_mode(self):
		meeting = make_type(hosts=[self.a, self.b], host_mode="Group")
		block(self.b, self.slot, at(self.monday, "11:30"))
		self.assertEqual(choose_host(meeting, self.slot, existing_owner=self.b), self.a)
