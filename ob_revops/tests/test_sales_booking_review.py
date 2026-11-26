"""Findings from the branch review, each pinned by the test that failed before its fix."""

import threading
from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, now_datetime

from ob_revops.sales import availability, booking_mail, booking_page, bookings, hosts
from ob_revops.sales.availability import to_utc_iso
from ob_revops.tests.booking_fixtures import make_host, make_type
from ob_revops.tests.test_sales_booking_availability import at, next_weekday, set_hours
from ob_revops.tests.test_sales_booking_book import BookingCase, visitor


class MailedCase(BookingCase):
	def setUp(self):
		super().setUp()
		patcher = patch("frappe.sendmail")
		self.sendmail = patcher.start()
		self.addCleanup(patcher.stop)

	def mails_to(self, address):
		return [c.kwargs for c in self.sendmail.call_args_list if address in (c.kwargs.get("recipients") or [])]


class TestTwoVisitorsAtOnce(IntegrationTestCase):
	"""Finding 1: under REPEATABLE READ a second visitor's stale snapshot didn't see the
	first booking. Needs committed fixtures and two real connections."""

	def setUp(self):
		frappe.set_user("Administrator")
		self.host = make_host()
		set_hours(self.host, [("Mon", "10:00", "18:00")])
		self.type = make_type(hosts=[self.host], host_mode="One person")
		self.slot = at(next_weekday(0), "11:00")
		frappe.db.commit()

	def tearDown(self):
		frappe.db.rollback()
		for name in frappe.get_all("Booking", {"meeting_type": self.type.name}, pluck="name"):
			booking = frappe.get_doc("Booking", name)
			for block in frappe.get_all("OB Time Entry", {"reference_name": name}, pluck="name"):
				frappe.db.delete("OB Time Entry", block)
			if booking.crm_task:
				frappe.db.delete("Event", {"reference_docname": booking.crm_task})
				frappe.db.delete("CRM Task", booking.crm_task)
			frappe.db.delete("CRM Lead", booking.reference_name)
			frappe.db.delete("Booking", name)
		frappe.delete_doc("Meeting Type", self.type.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_two_visitors_at_once_get_one_booking(self):
		site, sites_path, results, ready = frappe.local.site, frappe.local.sites_path, [], threading.Barrier(2)

		def visit(n):
			frappe.init(site=site, sites_path=sites_path)
			frappe.connect()
			frappe.set_user("Administrator")
			try:
				# A read first, as the page does: it fixes this transaction's snapshot.
				frappe.db.get_value("Meeting Type", self.type.name, "title")
				ready.wait()
				person = visitor(email=f"race-{n}-{frappe.generate_hash(length=5)}@example.com")
				with patch("frappe.sendmail"):
					# Through the page's own endpoint, as a visitor arrives.
					booking_page.book(
						self.type.name, to_utc_iso(self.slot), person["name"], person["email"], person["mobile"], person["company"]
					)
				frappe.db.commit()
				results.append("booked")
			except frappe.ValidationError as error:
				frappe.db.rollback()
				results.append("taken" if "just taken" in str(error) else f"error: {error}")
			except Exception as error:
				frappe.db.rollback()
				results.append(f"error: {error!r}")
			finally:
				frappe.destroy()

		threads = [threading.Thread(target=visit, args=(n,)) for n in range(2)]
		for thread in threads:
			thread.start()
		for thread in threads:
			thread.join(120)
		self.assertEqual(sorted(results), ["booked", "taken"])


class TestMeetLink(MailedCase):
	"""Finding 2: Frappe's Google sync stores the link with db.set_value, after insert."""

	def test_the_confirmation_carries_the_meet_link_google_made(self):
		original_insert = frappe.model.document.Document.insert

		def insert(doc, *args, **kwargs):
			result = original_insert(doc, *args, **kwargs)
			if doc.doctype == "Event":
				frappe.db.set_value("Event", doc.name, "google_meet_link", "https://meet.google.com/abc-defg-hij")
			return result

		with patch.object(frappe.model.document.Document, "insert", insert):
			booking = bookings.book(self.type.name, self.slot, visitor())
		self.assertEqual(booking.meet_link, "https://meet.google.com/abc-defg-hij")
		(mail,) = self.mails_to(booking.visitor_email)
		self.assertIn("https://meet.google.com/abc-defg-hij", mail["message"])


class TestEscaping(MailedCase):
	def test_visitor_text_is_escaped_in_emails(self):
		# CRM's own phone validation already refuses markup in the mobile number.
		booking = bookings.book(self.type.name, self.slot, visitor(name="<b>Asha</b> Raman"))
		(mail,) = self.mails_to(booking.visitor_email)
		self.assertNotIn("<b>Asha</b>", mail["message"])
		self.assertIn("&lt;b&gt;Asha&lt;/b&gt;", mail["message"])

	def test_the_booking_keeps_the_cleaned_name(self):
		booking = bookings.book(self.type.name, self.slot, visitor(name="  Asha   Raman  "))
		self.assertEqual(booking.visitor_name, "Asha Raman")


class TestManageLinks(MailedCase):
	def test_manage_still_works_when_the_type_is_switched_off(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		self.type.db_set("active", 0)
		view = booking_page.get_manage(booking.manage_token)
		self.assertEqual(view["days"], [])
		booking_page.cancel(booking.manage_token)
		self.assertEqual(frappe.db.get_value("Booking", booking.name, "status"), "Cancelled")

	def test_a_held_meeting_cannot_be_cancelled(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		booking.db_set("status", "Held")
		with self.assertRaises(frappe.ValidationError):
			bookings.cancel(booking.name, by="visitor")
		self.assertEqual(frappe.db.get_value("Booking", booking.name, "status"), "Held")

	def test_a_visitor_cannot_change_a_meeting_that_has_started(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		past = add_days(now_datetime(), -1)
		booking.db_set({"starts_on": past, "ends_on": past})
		with self.assertRaises(frappe.ValidationError):
			booking_page.cancel(booking.manage_token)


class TestDisabledHosts(BookingCase):
	def test_a_disabled_host_is_not_offered(self):
		frappe.db.set_value("User", self.host, "enabled", 0)
		self.type.reload()
		self.assertFalse(self.type.is_open())
		self.assertEqual(availability.slots_for_type(self.type, self.slot.date()), {})
		self.assertIsNone(hosts.choose_host(self.type, self.slot))


class TestShortNotice(MailedCase):
	def test_a_booking_inside_24h_gets_no_instant_24h_reminder(self):
		with patch("ob_revops.sales.bookings.now_datetime", return_value=self.slot - timedelta(hours=2)):
			booking = bookings.book(self.type.name, self.slot, visitor())
		self.assertEqual(frappe.db.get_value("Booking", booking.name, ["sent_24h", "sent_1h"]), (1, 0))


class TestAnswersReachCRM(MailedCase):
	def test_answers_are_on_the_demo_task_and_the_demos_page(self):
		from ob_revops.sales import demos

		answers = {"staff_size": "11-50", "current_system": "Tally", "notes": "Stock mismatch"}
		booking = bookings.book(self.type.name, self.slot, visitor(), answers=answers)
		description = frappe.db.get_value("CRM Task", booking.crm_task, "description")
		for value in answers.values():
			self.assertIn(value, description)
		week = (self.slot.date() - timedelta(days=self.slot.weekday()), self.slot.date() + timedelta(days=6))
		(row,) = [r for r in demos.get_bookings(*map(str, week)) if r["name"] == booking.name]
		self.assertEqual(row["answers"]["current_system"], "Tally")

	def test_a_returning_lead_is_noted_as_coming_back(self):
		person = visitor()
		lead = frappe.get_doc(
			doctype="CRM Lead", first_name="Asha", email=person["email"], lead_owner=self.host, source="Cold Call"
		).insert(ignore_permissions=True)
		bookings.book(self.type.name, self.slot, person)
		comments = frappe.get_all("Comment", {"reference_doctype": "CRM Lead", "reference_name": lead.name}, pluck="content")
		self.assertTrue(any("Came back through" in (c or "") for c in comments), comments)


class TestAssets(BookingCase):
	def test_page_assets_carry_a_version_so_deploys_reach_visitors(self):
		from ob_revops.www import book

		frappe.local.response_headers = frappe._dict()
		frappe.form_dict.slug = self.type.name
		context = frappe._dict()
		book.get_context(context)
		self.assertTrue(context.asset_version)
		html = frappe.render_template("ob_revops/www/book.html", context)
		self.assertIn(f"/assets/ob_revops/booking/booking.js?v={context.asset_version}", html)
		self.assertIn(f"/assets/ob_revops/booking/booking.css?v={context.asset_version}", html)


class TestBookingLinkKeepsItsKey(IntegrationTestCase):
	def test_the_link_is_made_by_post_so_its_new_key_is_saved(self):
		# Frappe rolls back writes made in a GET; a key made there never reached the
		# database and the visitor booked as a stranger.
		from ob_revops.sales.booking import get_booking_link

		self.assertEqual(frappe.allowed_http_methods_for_whitelisted_func.get(get_booking_link), ["POST"])
