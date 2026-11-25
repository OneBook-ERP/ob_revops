import frappe
from frappe.utils import get_datetime

from ob_revops.tasks import calendar
from ob_revops.tests.test_sales_booking_book import BookingCase, visitor
from ob_revops.sales import bookings


def event_of(booking):
	return frappe.get_doc("Event", {"reference_doctype": "CRM Task", "reference_docname": booking.crm_task})


class TestBookingEvent(BookingCase):
	def test_a_booking_event_lasts_the_booking(self):
		self.type.db_set("minutes", 60)
		booking = bookings.book(self.type.name, self.slot, visitor())
		event = event_of(booking)
		self.assertEqual(get_datetime(event.starts_on), get_datetime(booking.starts_on))
		self.assertEqual(get_datetime(event.ends_on), get_datetime(booking.ends_on))

	def test_a_booking_event_invites_the_team_not_the_visitor(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		emails = sorted(p.email for p in event_of(booking).event_participants)
		self.assertEqual(emails, sorted([self.host, self.helper]))
		self.assertNotIn(booking.visitor_email, emails)

	def test_meet_is_requested_only_for_google_meet_types_on_a_synced_calendar(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		values = calendar.booking_event_values(booking, synced=True)
		self.assertEqual(values["add_video_conferencing"], 1)
		self.assertEqual(calendar.booking_event_values(booking, synced=False)["add_video_conferencing"], 0)
		self.type.db_set({"location": "Office", "location_detail": "Onebook, Chennai"})
		booking.reload()
		values = calendar.booking_event_values(booking, synced=True)
		self.assertEqual(values["add_video_conferencing"], 0)
		self.assertEqual(values["location"], "Onebook, Chennai")

	def test_meet_link_lands_on_the_booking(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		event = event_of(booking)
		# As Frappe's Google sync leaves it after Google made the conference.
		event.google_meet_link = "https://meet.google.com/abc-defg-hij"
		event.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Booking", booking.name, "meet_link"), "https://meet.google.com/abc-defg-hij")
