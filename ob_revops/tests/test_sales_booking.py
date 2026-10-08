import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, getdate, today

from ob_revops.sales import booking
from ob_revops.tests.sales_fixtures import make_deal, make_lead, make_user, set_settings


def next_monday():
	day = getdate(add_days(today(), 3))
	while day.weekday() != 0:
		day = getdate(add_days(day, 1))
	return day


class TestDemoBooking(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		set_settings(
			booking_day_start="10:00:00",
			booking_day_end="13:00:00",
			booking_working_days="Mon,Tue,Wed,Thu,Fri",
			booking_slot_minutes=60,
			booking_days_ahead=14,
			booking_min_notice_hours=12,
		)
		self.owner = make_user("seller", "Sales User")
		self.day = next_monday()

	def tearDown(self):
		frappe.set_user("Administrator")

	def deal_key(self, **values):
		deal = make_deal(deal_owner=self.owner, **values)
		return deal, booking.booking_key("CRM Deal", deal.name)

	def test_the_link_key_is_stable(self):
		deal, key = self.deal_key()
		self.assertEqual(booking.booking_key("CRM Deal", deal.name), key)
		self.assertIn(key, booking.get_booking_link("CRM Deal", deal.name))

	def test_slots_follow_working_hours_and_skip_the_owners_blocks(self):
		_, key = self.deal_key()
		self.assertEqual(booking.slot_starts(key, self.day), ["10:00", "11:00", "12:00"])
		frappe.get_doc(
			doctype="OB Time Entry",
			user=self.owner,
			title="Busy",
			from_time=f"{self.day} 10:30:00",
			to_time=f"{self.day} 11:15:00",
		).insert(ignore_permissions=True)
		self.assertEqual(booking.slot_starts(key, self.day), ["12:00"])

	def test_no_slots_on_a_day_off_or_past_the_horizon(self):
		_, key = self.deal_key()
		self.assertEqual(booking.slot_starts(key, add_days(self.day, 6)), [])
		self.assertEqual(booking.slot_starts(key, add_days(today(), 30)), [])

	def test_a_guest_booking_makes_the_demo_task_and_moves_the_deal(self):
		deal, key = self.deal_key()
		frappe.set_user("Guest")
		result = booking.book(key, f"{self.day} 11:00", "Asha", "asha@example.com", "Stock module please")
		frappe.set_user("Administrator")
		task = frappe.get_doc("CRM Task", result["task"])
		self.assertEqual((task.reference_doctype, task.reference_docname), ("CRM Deal", deal.name))
		self.assertEqual(task.assigned_to, self.owner)
		self.assertEqual(get_datetime(task.due_date), get_datetime(f"{self.day} 11:00:00"))
		self.assertEqual(frappe.db.get_value("CRM Deal", deal.name, "status"), "Demo / Process Audit")
		self.assertEqual(booking.slot_starts(key, self.day), ["10:00", "12:00"])

	def test_a_taken_slot_cannot_be_booked_twice(self):
		_, key = self.deal_key()
		booking.book(key, f"{self.day} 10:00", "A", "a@example.com")
		with self.assertRaises(frappe.ValidationError):
			booking.book(key, f"{self.day} 10:00", "B", "b@example.com")

	def test_booking_from_a_lead_marks_it_connected_and_hot(self):
		lead = make_lead(lead_owner=self.owner)
		key = booking.booking_key("CRM Lead", lead.name)
		booking.book(key, f"{self.day} 12:00", "R", "r@example.com")
		self.assertEqual(
			frappe.db.get_value("CRM Lead", lead.name, ["status", "lead_temperature"]), ("Connected", "Hot")
		)

	def test_an_unknown_key_finds_nothing(self):
		with self.assertRaises(frappe.DoesNotExistError):
			booking.slot_starts("nope", self.day)
