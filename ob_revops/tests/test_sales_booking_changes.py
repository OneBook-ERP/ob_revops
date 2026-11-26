from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_datetime, now_datetime

from ob_revops.sales import availability, bookings
from ob_revops.tests.booking_fixtures import make_host
from ob_revops.tests.test_sales_booking_availability import at, set_hours
from ob_revops.tests.test_sales_booking_book import BookingCase, visitor
from ob_revops.tests.test_sales_booking_calendar import event_of


class ChangeCase(BookingCase):
	def setUp(self):
		super().setUp()
		self.told = patch.object(bookings, "_tell")
		self.tell = self.told.start()
		self.booking = bookings.book(self.type.name, self.slot, visitor())
		self.later = at(self.slot.date(), "15:00")

	def tearDown(self):
		self.told.stop()
		super().tearDown()

	def in_the_past(self):
		start = add_days(now_datetime(), -1)
		self.booking.db_set({"starts_on": start, "ends_on": start})
		self.booking.reload()


class TestReschedule(ChangeCase):
	def test_reschedule_moves_blocks_task_and_event(self):
		booking = bookings.reschedule(self.booking.name, self.later, by="visitor")
		self.assertEqual((booking.status, get_datetime(booking.starts_on)), ("Rescheduled", self.later))
		self.assertTrue(all(get_datetime(b.from_time) == self.later for b in self.blocks(booking)))
		self.assertEqual(get_datetime(frappe.db.get_value("CRM Task", booking.crm_task, "due_date")), self.later)
		self.assertEqual(get_datetime(event_of(booking).starts_on), self.later)
		self.tell.assert_called_with(booking, "rescheduled")

	def test_reschedule_frees_the_old_time(self):
		bookings.reschedule(self.booking.name, self.later, by="host")
		self.assertIn(self.slot, availability.free_slots(self.type, self.host, self.slot.date()))

	def test_reschedule_to_a_taken_time_is_refused(self):
		bookings.book(self.type.name, self.later, visitor())
		with self.assertRaisesRegex(frappe.ValidationError, "That time was just taken"):
			bookings.reschedule(self.booking.name, self.later, by="visitor")
		self.assertEqual(get_datetime(frappe.db.get_value("Booking", self.booking.name, "starts_on")), self.slot)

	def test_moving_the_event_in_google_reschedules_the_booking(self):
		event = event_of(self.booking)
		moved = at(self.slot.date(), "16:10")
		event.starts_on, event.ends_on = moved, at(self.slot.date(), "16:40")
		event.save(ignore_permissions=True)
		booking = frappe.get_doc("Booking", self.booking.name)
		self.assertEqual((booking.status, get_datetime(booking.starts_on)), ("Rescheduled", moved))
		self.assertTrue(all(get_datetime(b.from_time) == moved for b in self.blocks(booking)))
		self.tell.assert_called()


class TestCancel(ChangeCase):
	def test_cancel_frees_the_slot(self):
		booking = bookings.cancel(self.booking.name, by="visitor", reason="Clash")
		self.assertEqual((booking.status, booking.cancel_reason), ("Cancelled", "Clash"))
		self.assertEqual(self.blocks(booking), [])
		self.assertEqual(frappe.db.get_value("CRM Task", booking.crm_task, "status"), "Canceled")
		self.assertEqual(event_of(booking).status, "Cancelled")
		self.assertIn(self.slot, availability.free_slots(self.type, self.host, self.slot.date()))
		self.tell.assert_called_with(booking, "cancelled")

	def test_a_cancelled_booking_cannot_be_rescheduled(self):
		bookings.cancel(self.booking.name, by="host")
		with self.assertRaises(frappe.ValidationError):
			bookings.reschedule(self.booking.name, self.later, by="visitor")


class TestOutcome(ChangeCase):
	def test_outcome_before_the_meeting_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "after the meeting"):
			bookings.mark_outcome(self.booking.name, "Held")

	def test_held_closes_the_demo_task(self):
		self.in_the_past()
		booking = bookings.mark_outcome(self.booking.name, "Held")
		self.assertEqual(booking.status, "Held")
		self.assertEqual(frappe.db.get_value("CRM Task", booking.crm_task, ["status", "outcome"]), ("Done", "Done"))

	def test_no_show_keeps_the_block(self):
		self.in_the_past()
		booking = bookings.mark_outcome(self.booking.name, "No-show")
		self.assertEqual(booking.status, "No-show")
		self.assertEqual(len(self.blocks(booking)), 2)
		self.assertNotIn(frappe.db.get_value("CRM Task", booking.crm_task, "status"), ("Done", "Canceled"))


class TestAddPerson(ChangeCase):
	def test_an_added_person_gets_a_block_but_slots_are_unchanged(self):
		extra = make_host()
		set_hours(extra, [("Mon", "09:00", "10:00")])
		before = availability.slots_for_type(self.type, self.slot.date())
		booking = bookings.add_person(self.booking.name, extra)
		self.assertIn((extra, "Added"), [(row.user, row.role) for row in booking.attendees])
		self.assertIn(extra, [b.user for b in self.blocks(booking)])
		self.assertIn(frappe.db.get_value("User", extra, "email"), [p.email for p in event_of(booking).event_participants])
		self.assertEqual(availability.slots_for_type(self.type, self.slot.date()), before)
		self.tell.assert_called_with(booking, "added", extra)
