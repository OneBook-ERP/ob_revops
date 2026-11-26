from unittest.mock import patch

import frappe
from frappe.utils import get_datetime

from ob_revops.sales import booking as booking_link
from ob_revops.sales import booking_page
from ob_revops.sales.availability import to_utc_iso
from ob_revops.tests.booking_fixtures import make_type
from ob_revops.tests.sales_fixtures import make_deal
from ob_revops.tests.test_sales_booking_book import BookingCase


class PageCase(BookingCase):
	def setUp(self):
		super().setUp()
		patcher = patch("frappe.sendmail")
		patcher.start()
		self.addCleanup(patcher.stop)

	def guest_book(self, **values):
		frappe.set_user("Guest")
		try:
			return booking_page.book(
				**{
					"slug": self.type.name,
					"start": to_utc_iso(self.slot),
					"name": "Asha Raman",
					"email": f"asha-{frappe.generate_hash(length=6)}@example.com",
					"mobile": "+919812345678",
					"company": "Raman Glass",
					"consent": 1,
					"time_zone": "Asia/Kolkata",
					**values,
				}
			)
		finally:
			frappe.set_user("Administrator")


class TestPage(PageCase):
	def test_page_lists_days_and_utc_slots(self):
		page = booking_page.get_page(self.type.name)
		self.assertTrue(page["open"])
		self.assertEqual(page["type"]["title"], self.type.title)
		day = next(d for d in page["days"] if d["date"] == str(self.slot.date()))
		self.assertIn(to_utc_iso(self.slot), day["slots"])

	def test_page_for_a_type_without_hosts_says_closed(self):
		closed = make_type(hosts=[])
		page = booking_page.get_page(closed.name)
		self.assertEqual((page["open"], page["days"]), (False, []))
		frappe.set_user("Guest")
		with self.assertRaises(frappe.ValidationError):
			booking_page.book(closed.name, to_utc_iso(self.slot), "A B", "a@example.com", consent=0)

	def test_an_inactive_or_unknown_type_is_not_found(self):
		self.type.db_set("active", 0)
		with self.assertRaises(frappe.DoesNotExistError):
			booking_page.get_page(self.type.name)
		with self.assertRaises(frappe.DoesNotExistError):
			booking_page.get_page("no-such-type")


class TestGuestBooking(PageCase):
	def test_guest_booking_creates_booking_and_returns_token(self):
		result = self.guest_book()
		booking = frappe.get_doc("Booking", {"manage_token": result["booking"]})
		self.assertEqual(get_datetime(booking.starts_on), self.slot)
		self.assertEqual(result["start"], to_utc_iso(self.slot))
		self.assertEqual(booking.visitor_time_zone, "Asia/Kolkata")

	def test_honeypot_creates_nothing(self):
		before = frappe.db.count("Booking")
		result = self.guest_book(website="https://spam.example")
		self.assertTrue(result["booking"])
		self.assertEqual(frappe.db.count("Booking"), before)

	def test_invalid_email_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "valid email"):
			self.guest_book(email="not-an-email")

	def test_a_per_lead_key_books_for_that_record(self):
		deal = make_deal(deal_owner=self.host, status="Discovery Done")
		key = booking_link.booking_key("CRM Deal", deal.name)
		result = self.guest_book(k=key)
		booking = frappe.get_doc("Booking", {"manage_token": result["booking"]})
		self.assertEqual((booking.reference_doctype, booking.reference_name), ("CRM Deal", deal.name))


class TestManage(PageCase):
	def test_manage_token_reschedules_and_cancels(self):
		token = self.guest_book()["booking"]
		frappe.set_user("Guest")
		view = booking_page.get_manage(token)
		self.assertEqual(view["start"], to_utc_iso(self.slot))
		later = self.slot.replace(hour=15)
		booking_page.reschedule(token, to_utc_iso(later))
		self.assertEqual(get_datetime(frappe.db.get_value("Booking", {"manage_token": token}, "starts_on")), later)
		booking_page.cancel(token, reason="Clash")
		self.assertEqual(frappe.db.get_value("Booking", {"manage_token": token}, "status"), "Cancelled")

	def test_wrong_token_is_not_found(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.DoesNotExistError):
			booking_page.get_manage("x" * 32)


class TestLinks(PageCase):
	def test_the_copied_link_points_at_the_new_page(self):
		deal = make_deal(deal_owner=self.host)
		link = booking_link.get_booking_link("CRM Deal", deal.name)
		self.assertIn(f"/book/{booking_link.default_slug()}?k=", link)

	def test_old_book_demo_link_redirects_with_its_key(self):
		from ob_revops.www import book_demo

		frappe.form_dict.k = "abc123"
		with self.assertRaises(frappe.Redirect):
			book_demo.get_context(frappe._dict())
		self.assertTrue(frappe.local.flags.redirect_location.endswith(f"/book/{booking_link.default_slug()}?k=abc123"))

	def test_frame_ancestors_lists_the_embed_domains(self):
		from ob_revops.www import book

		self.type.db_set("embed_domains", "https://onebook.app\nhttps://www.onebook.app")
		frappe.local.response_headers = frappe._dict()
		frappe.form_dict.slug = self.type.name
		context = frappe._dict()
		book.get_context(context)
		policy = frappe.local.response_headers["Content-Security-Policy"]
		self.assertEqual(policy, "frame-ancestors 'self' https://onebook.app https://www.onebook.app")
		self.assertEqual(context.meeting.slug, self.type.name)
