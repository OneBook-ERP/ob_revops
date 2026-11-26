import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.sales import setup
from ob_revops.tests.booking_fixtures import make_host, make_type
from ob_revops.tests.sales_fixtures import make_user


class TestMeetingType(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_a_slug_is_lowercase_and_url_safe(self):
		with self.assertRaises(frappe.ValidationError):
			make_type(slug="Free Audit!")

	def test_one_person_mode_needs_exactly_one_host(self):
		with self.assertRaises(frappe.ValidationError):
			make_type(hosts=[make_host(), make_host()], host_mode="One person")

	def test_round_robin_without_hosts_saves_but_is_closed(self):
		doc = make_type(hosts=[])
		self.assertFalse(doc.is_open())
		doc.append("hosts", {"user": make_host()})
		self.assertTrue(doc.is_open())

	def test_seed_creates_the_free_process_audit_once(self):
		frappe.db.delete("Meeting Type")
		self.assertEqual(setup.ensure_meeting_type(), "free-process-audit")
		doc = frappe.get_doc("Meeting Type", "free-process-audit")
		self.assertEqual((doc.title, doc.minutes, doc.host_mode), ("Free Process Audit", 30, "Round robin"))
		self.assertIsNone(setup.ensure_meeting_type())

	def test_a_sales_user_cannot_edit_meeting_types(self):
		frappe.set_user(make_user("mt-rep", "Sales User"))
		self.assertTrue(frappe.has_permission("Meeting Type", "read"))
		self.assertFalse(frappe.has_permission("Meeting Type", "write"))
		frappe.set_user(make_user("mt-manager", "Sales Manager"))
		self.assertTrue(frappe.has_permission("Meeting Type", "write"))


class TestBookingModel(IntegrationTestCase):
	def test_a_booking_gets_an_unguessable_manage_token(self):
		host = make_host()
		meeting = make_type(hosts=[host])
		booking = frappe.get_doc(
			doctype="Booking",
			meeting_type=meeting.name,
			starts_on="2026-12-04 11:00:00",
			ends_on="2026-12-04 11:30:00",
			host=host,
			visitor_name="Asha",
			visitor_email="asha@example.com",
		).insert(ignore_permissions=True)
		self.assertEqual(len(booking.manage_token), 32)
