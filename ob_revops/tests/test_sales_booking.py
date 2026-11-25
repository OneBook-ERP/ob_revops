import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.sales import booking
from ob_revops.tests.sales_fixtures import make_deal, make_lead, make_user

# Slots and guest bookings moved to the meeting-type booking: see
# test_sales_booking_availability, _book and _page.


class TestBookingLink(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.owner = make_user("seller", "Sales User")

	def test_the_link_key_is_stable(self):
		deal = make_deal(deal_owner=self.owner)
		key = booking.booking_key("CRM Deal", deal.name)
		self.assertEqual(booking.booking_key("CRM Deal", deal.name), key)
		self.assertIn(key, booking.get_booking_link("CRM Deal", deal.name))

	def test_a_key_finds_its_record_and_owner(self):
		lead = make_lead(lead_owner=self.owner)
		record = booking.find(booking.booking_key("CRM Lead", lead.name))
		self.assertEqual((record.doctype, record.name, record.owner), ("CRM Lead", lead.name, self.owner))

	def test_an_unknown_key_finds_nothing(self):
		with self.assertRaises(frappe.DoesNotExistError):
			booking.find("nope")

	def test_only_leads_and_deals_have_a_link(self):
		with self.assertRaises(frappe.ValidationError):
			booking.get_booking_link("CRM Task", "x")
