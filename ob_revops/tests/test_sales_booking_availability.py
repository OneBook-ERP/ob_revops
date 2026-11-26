from datetime import datetime, time, timedelta

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from ob_revops.sales import availability
from ob_revops.tests.booking_fixtures import make_host, make_type


def next_weekday(weekday):
	"""The next date (from tomorrow) falling on this weekday, Monday = 0."""
	day = getdate(add_days(today(), 1))
	return day + timedelta(days=(weekday - day.weekday()) % 7)


def at(day, hhmm):
	return datetime.combine(day, time.fromisoformat(hhmm))


def set_hours(user, rows):
	if frappe.db.exists("Host Availability", user):
		frappe.delete_doc("Host Availability", user, ignore_permissions=True, force=True)
	frappe.get_doc(
		{"doctype": "Host Availability", "user": user, "days": [{"weekday": d, "starts": s, "ends": e} for d, s, e in rows]}
	).insert(ignore_permissions=True)


def block(user, start, end, **values):
	return frappe.get_doc(
		{"doctype": "OB Time Entry", "user": user, "from_time": start, "to_time": end, "title": "Busy", **values}
	).insert(ignore_permissions=True)


def hhmm(slots):
	return [slot.strftime("%H:%M") for slot in slots]


class AvailabilityCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.host = make_host()
		set_hours(self.host, [("Mon", "14:00", "16:00")])
		self.type = make_type(hosts=[self.host])
		self.monday = next_weekday(0)


class TestFreeSlots(AvailabilityCase):
	def test_slots_follow_the_hosts_own_hours(self):
		self.assertEqual(
			hhmm(availability.free_slots(self.type, self.host, self.monday)), ["14:00", "14:30", "15:00", "15:30"]
		)

	def test_a_weekday_without_hours_is_off(self):
		self.assertEqual(availability.free_slots(self.type, self.host, self.monday + timedelta(days=1)), [])

	def test_a_my_day_block_hides_its_time(self):
		block(self.host, at(self.monday, "14:30"), at(self.monday, "15:00"))
		self.assertNotIn("14:30", hhmm(availability.free_slots(self.type, self.host, self.monday)))

	def test_a_bookings_buffer_also_hides_the_next_slot(self):
		self.type.db_set("buffer_minutes", 15)
		booking = frappe.get_doc(
			doctype="Booking",
			meeting_type=self.type.name,
			starts_on=at(self.monday, "14:00"),
			ends_on=at(self.monday, "14:30"),
			host=self.host,
			visitor_email="v@example.com",
		).insert(ignore_permissions=True)
		entry = block(self.host, at(self.monday, "14:00"), at(self.monday, "14:30"))
		# My Day only accepts Booking references once bookings exist (Task 4); the field is what matters here.
		entry.db_set({"reference_doctype": "Booking", "reference_name": booking.name})
		slots = hhmm(availability.free_slots(self.type, self.host, self.monday))
		self.assertNotIn("14:30", slots)
		self.assertIn("15:00", slots)

	def test_a_holiday_has_no_slots(self):
		holidays = frappe.get_doc(
			doctype="Holiday List",
			holiday_list_name=f"Booking test {frappe.generate_hash(length=5)}",
			from_date=add_days(self.monday, -30),
			to_date=add_days(self.monday, 30),
			holidays=[{"holiday_date": self.monday, "description": "Test holiday"}],
		).insert(ignore_permissions=True)
		frappe.db.set_value("Employee", {"user_id": self.host}, "holiday_list", holidays.name)
		self.assertEqual(availability.free_slots(self.type, self.host, self.monday), [])

	def test_approved_leave_has_no_slots(self):
		if "hrms" not in frappe.get_installed_apps():
			self.skipTest("Leave comes from HRMS")
		leave = frappe.new_doc("Leave Application")
		leave.update(
			{
				"employee": frappe.db.get_value("Employee", {"user_id": self.host}),
				"from_date": self.monday,
				"to_date": self.monday,
				"status": "Approved",
				"docstatus": 1,
				"leave_type": "Casual Leave",
				"company": frappe.db.get_value("Employee", {"user_id": self.host}, "company"),
			}
		)
		leave.set_new_name()
		leave.db_insert()
		self.assertEqual(availability.free_slots(self.type, self.host, self.monday), [])

	def test_a_synced_google_event_hides_its_time(self):
		event = frappe.get_doc(
			doctype="Event",
			subject="Dentist",
			event_type="Private",
			starts_on=at(self.monday, "15:00"),
			ends_on=at(self.monday, "15:30"),
		).insert(ignore_permissions=True)
		# As Frappe's Google sync leaves it: owned by the host, marked synced.
		event.db_set({"owner": self.host, "sync_with_google_calendar": 1})
		self.assertNotIn("15:00", hhmm(availability.free_slots(self.type, self.host, self.monday)))

	def test_a_submitted_day_has_no_slots(self):
		frappe.db.sql(
			"insert into `tabTimesheet` (name, user, start_date, docstatus, creation, modified) values (%s, %s, %s, 1, now(), now())",
			(f"TS-TEST-{frappe.generate_hash(length=6)}", self.host, self.monday),
		)
		self.assertEqual(availability.free_slots(self.type, self.host, self.monday), [])

	def test_minimum_notice_and_days_ahead_are_respected(self):
		self.type.db_set("days_ahead", 0)
		self.assertEqual(availability.free_slots(self.type, self.host, self.monday), [])
		self.type.db_set("days_ahead", 14)
		self.type.db_set("min_notice_hours", 24 * 30)
		self.assertEqual(availability.free_slots(self.type, self.host, self.monday), [])

	def test_the_daily_cap_closes_the_day_for_that_host(self):
		self.type.db_set("max_per_host_per_day", 1)
		frappe.get_doc(
			doctype="Booking",
			meeting_type=self.type.name,
			starts_on=at(self.monday, "10:00"),
			ends_on=at(self.monday, "10:30"),
			host=self.host,
			visitor_email="v@example.com",
		).insert(ignore_permissions=True)
		self.assertEqual(availability.free_slots(self.type, self.host, self.monday), [])


class TestTypeSlots(AvailabilityCase):
	def test_group_slots_are_the_union_of_hosts(self):
		other = make_host()
		set_hours(other, [("Mon", "15:00", "17:00")])
		meeting = make_type(hosts=[self.host, other], host_mode="Group")
		slots = availability.slots_for_type(meeting, self.monday)
		self.assertEqual(hhmm(sorted(slots)), ["14:00", "14:30", "15:00", "15:30", "16:00", "16:30"])
		self.assertEqual(sorted(slots[at(self.monday, "15:00")]), sorted([self.host, other]))
		self.assertEqual(slots[at(self.monday, "16:00")], [other])

	def test_no_hosts_means_no_slots(self):
		meeting = make_type(hosts=[])
		self.assertEqual(availability.slots_for_type(meeting, self.monday), {})
		self.assertEqual(availability.days_with_slots(meeting), [])

	def test_days_with_slots_lists_bookable_days(self):
		self.assertIn(self.monday, availability.days_with_slots(self.type))
		self.assertNotIn(self.monday + timedelta(days=1), availability.days_with_slots(self.type))

	def test_slots_are_returned_in_utc(self):
		with self.patch_timezone("Asia/Kolkata"):
			self.assertEqual(availability.to_utc_iso(datetime(2026, 12, 4, 11, 0)), "2026-12-04T05:30:00Z")
			self.assertEqual(availability.from_utc_iso("2026-12-04T05:30:00Z"), datetime(2026, 12, 4, 11, 0))

	def patch_timezone(self, zone):
		from unittest.mock import patch

		return patch("ob_revops.sales.availability.get_system_timezone", return_value=zone)
