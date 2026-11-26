from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import get_datetime

from ob_revops.sales import booking_mail, bookings
from ob_revops.tasks.reminders import digest_for
from ob_revops.tests.test_sales_booking_book import BookingCase, visitor


class MailCase(BookingCase):
	"""Test sites have no outgoing email account, so mail is caught here."""

	def setUp(self):
		super().setUp()
		patcher = patch("frappe.sendmail")
		self.sendmail = patcher.start()
		self.addCleanup(patcher.stop)
		self.type.db_set({"location": "Fixed link", "location_detail": "https://meet.example.com/onebook"})

	def mails_to(self, address):
		return [c.kwargs for c in self.sendmail.call_args_list if address in (c.kwargs.get("recipients") or [])]

	def invite(self, mail):
		(attachment,) = mail["attachments"]
		self.assertEqual(attachment["fname"], "invite.ics")
		return attachment["fcontent"]


class TestVisitorMail(MailCase):
	def test_confirmation_carries_ics_meet_and_manage_link(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		(mail,) = self.mails_to(booking.visitor_email)
		self.assertIn("https://meet.example.com/onebook", mail["message"])
		self.assertIn(booking_mail.public_url(f"/book/manage?t={booking.manage_token}"), mail["message"])
		ics = self.invite(mail)
		self.assertIn("BEGIN:VCALENDAR", ics)
		self.assertIn("METHOD:REQUEST", ics)
		self.assertIn(f"UID:booking-{booking.name}@", ics)
		self.assertIn("https://meet.example.com/onebook", ics)

	def test_visitor_email_uses_visitor_time_zone(self):
		with patch("ob_revops.sales.booking_mail.get_system_timezone", return_value="Asia/Kolkata"):
			booking = bookings.book(self.type.name, self.slot, visitor(), time_zone="Europe/Copenhagen")
		(mail,) = self.mails_to(booking.visitor_email)
		# 11:00 in India is 06:30 in Copenhagen in winter.
		self.assertIn("06:30", mail["message"])
		self.assertIn("Europe/Copenhagen", mail["message"])

	def test_ics_cancel_has_higher_sequence(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		first = booking_mail.ics(booking)
		booking = bookings.cancel(booking.name, by="visitor")
		cancelled = booking_mail.ics(booking, method="CANCEL")
		self.assertIn("METHOD:CANCEL", cancelled)
		self.assertGreater(_sequence(cancelled), _sequence(first))

	def test_reschedule_and_cancel_tell_the_visitor(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		bookings.reschedule(booking.name, self.slot + timedelta(hours=4), by="host")
		bookings.cancel(booking.name, by="host")
		subjects = [m["subject"] for m in self.mails_to(booking.visitor_email)]
		self.assertEqual(len(subjects), 3)
		self.assertIn("moved", subjects[1].lower())
		self.assertIn("cancelled", subjects[2].lower())

	def test_links_use_the_public_base_url(self):
		frappe.db.set_single_value("FCRM Settings", "booking_public_base_url", "https://onebook.app/")
		try:
			self.assertEqual(booking_mail.public_url("/book/x"), "https://onebook.app/book/x")
		finally:
			frappe.db.set_single_value("FCRM Settings", "booking_public_base_url", None)


class TestReminders(MailCase):
	def test_reminders_go_once_at_24h_1h_and_15m(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		start = get_datetime(booking.starts_on)
		self.sendmail.reset_mock()
		for minutes_before in (23 * 60, 23 * 60, 50, 50, 10, 10):
			booking_mail.send_due_reminders(now=start - timedelta(minutes=minutes_before))
		self.assertEqual(len(self.mails_to(booking.visitor_email)), 2)
		self.assertEqual(frappe.db.get_value("Booking", booking.name, ["sent_24h", "sent_1h", "sent_15m"]), (1, 1, 1))
		self.assertEqual(len(_bell(self.host, "starts in 15 minutes")), 1)

	def test_switched_off_reminders_are_not_sent(self):
		self.type.db_set({"remind_visitor_24h": 0, "remind_visitor_1h": 0})
		booking = bookings.book(self.type.name, self.slot, visitor())
		self.sendmail.reset_mock()
		booking_mail.send_due_reminders(now=get_datetime(booking.starts_on) - timedelta(minutes=50))
		self.assertEqual(self.mails_to(booking.visitor_email), [])

	def test_cancelled_bookings_get_no_reminders(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		bookings.cancel(booking.name, by="host")
		self.sendmail.reset_mock()
		booking_mail.send_due_reminders(now=get_datetime(booking.starts_on) - timedelta(minutes=50))
		self.assertEqual(self.mails_to(booking.visitor_email), [])

	def test_the_morning_digest_lists_the_days_demos(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		digest = digest_for(self.host, self.slot.date())
		self.assertIn(bookings.record_title(booking.name), [item["title"] for item in digest["booked"]])


class TestHostAlerts(MailCase):
	def test_host_is_alerted_on_new_reschedule_and_cancel(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		bookings.reschedule(booking.name, self.slot + timedelta(hours=4), by="visitor")
		bookings.cancel(booking.name, by="visitor")
		texts = [n.message for n in _bell(self.host)]
		self.assertEqual(len(texts), 3)
		self.assertEqual(len(_bell(self.helper)), 3)

	def test_an_added_person_is_told(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		from ob_revops.tests.booking_fixtures import make_host

		extra = make_host()
		bookings.add_person(booking.name, extra)
		self.assertEqual(len(_bell(extra)), 1)


def _sequence(ics):
	return int(next(line.split(":", 1)[1] for line in ics.splitlines() if line.startswith("SEQUENCE:")))


def _bell(user, contains=None):
	rows = frappe.get_all(
		"CRM Notification",
		filters={"to_user": user, "notification_type_doctype": "Booking"},
		fields=["message"],
	)
	return [row for row in rows if not contains or contains in row.message]
