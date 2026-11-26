import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_datetime

from ob_projects.api.blocks import move_block

from ob_revops.api import my_day
from ob_revops.sales import bookings
from ob_revops.tests.booking_fixtures import make_host, make_type
from ob_revops.tests.cycle_fixtures import make_campaign
from ob_revops.tests.sales_fixtures import make_deal
from ob_revops.tests.test_sales_booking_availability import at, next_weekday, set_hours


def visitor(**values):
	tag = frappe.generate_hash(length=6)
	return {
		"name": "Asha Raman",
		"email": f"asha-{tag}@example.com",
		"mobile": f"+9198{frappe.generate_hash(length=8).translate(str.maketrans('abcdef', '123456'))[:8]}",
		"company": f"Raman Glass {tag}",
		**values,
	}


class BookingCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.host = make_host()
		self.helper = make_host()
		set_hours(self.host, [("Mon", "10:00", "18:00")])
		self.type = make_type(hosts=[self.host], host_mode="One person", also_invite=[{"user": self.helper}])
		self.slot = at(next_weekday(0), "11:00")

	def tearDown(self):
		frappe.set_user("Administrator")

	def blocks(self, booking):
		return frappe.get_all(
			"OB Time Entry",
			filters={"reference_doctype": "Booking", "reference_name": booking.name},
			fields=["user", "from_time", "to_time", "title"],
		)


class TestBook(BookingCase):
	def test_a_new_visitor_becomes_a_lead_with_source_and_campaign(self):
		campaign = make_campaign()
		touch = {"utm_source": "linkedin", "utm_medium": "social", "utm_campaign": campaign.name}
		booking = bookings.book(self.type.name, self.slot, visitor(), touch=touch, consent=1)
		self.assertEqual(booking.reference_doctype, "CRM Lead")
		lead = frappe.get_doc("CRM Lead", booking.reference_name)
		self.assertEqual(lead.source, "LinkedIn Organic")
		self.assertEqual(lead.campaign, campaign.name)
		self.assertEqual(lead.organization, booking.visitor_company)

	def test_existing_lead_is_reused_and_owner_presents(self):
		owner = make_host()
		set_hours(owner, [("Mon", "10:00", "18:00")])
		meeting = make_type(hosts=[self.host, owner], host_mode="Round robin")
		person = visitor()
		lead = frappe.get_doc(
			doctype="CRM Lead",
			first_name="Asha",
			email=person["email"],
			mobile_no=person["mobile"],
			lead_owner=owner,
			source="Cold Call",
		).insert(ignore_permissions=True)
		leads_before = frappe.db.count("CRM Lead")
		booking = bookings.book(meeting.name, self.slot, person)
		self.assertEqual(frappe.db.count("CRM Lead"), leads_before)
		self.assertEqual((booking.reference_doctype, booking.reference_name), ("CRM Lead", lead.name))
		self.assertEqual(booking.host, owner)

	def test_a_lead_without_owner_gets_the_host(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		self.assertEqual(frappe.db.get_value("CRM Lead", booking.reference_name, "lead_owner"), self.host)

	def test_booking_makes_a_demo_task_for_the_host(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		task = frappe.get_doc("CRM Task", booking.crm_task)
		self.assertEqual((task.task_type, task.assigned_to), ("Demo", self.host))
		self.assertEqual(get_datetime(task.due_date), self.slot)
		self.assertEqual((task.reference_doctype, task.reference_docname), ("CRM Lead", booking.reference_name))

	def test_every_attendee_gets_a_block_and_the_task_is_not_a_waiting_card(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		self.assertEqual(sorted(b.user for b in self.blocks(booking)), sorted([self.host, self.helper]))
		self.assertTrue(all(get_datetime(b.from_time) == self.slot for b in self.blocks(booking)))
		self.assertEqual(
			sorted((row.user, row.role) for row in booking.attendees),
			sorted([(self.host, "Host"), (self.helper, "Invited")]),
		)
		waiting = my_day.waiting(self.host, self.slot.date(), with_project_tasks=False)
		self.assertNotIn(booking.crm_task, [item["name"] for item in waiting["crm_tasks"]])

	def test_the_lead_moves_to_connected_and_hot(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		self.assertEqual(
			frappe.db.get_value("CRM Lead", booking.reference_name, ["status", "lead_temperature"]),
			("Connected", "Hot"),
		)

	def test_two_bookings_for_one_slot_leave_one(self):
		bookings.book(self.type.name, self.slot, visitor())
		with self.assertRaisesRegex(frappe.ValidationError, "That time was just taken. Pick another one."):
			bookings.book(self.type.name, self.slot, visitor())
		self.assertEqual(frappe.db.count("Booking", {"meeting_type": self.type.name}), 1)

	def test_a_time_outside_the_slots_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "That time was just taken"):
			bookings.book(self.type.name, at(self.slot.date(), "11:10"), visitor())

	def test_a_booking_block_cannot_be_moved_on_my_day(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		name = frappe.db.get_value("OB Time Entry", {"reference_name": booking.name, "user": self.host})
		frappe.set_user(self.host)
		with self.assertRaisesRegex(frappe.ValidationError, "Reschedule from Demos so the visitor is told"):
			move_block(name, at(self.slot.date(), "15:00"), at(self.slot.date(), "15:30"))

	def test_a_booking_block_cannot_be_deleted_on_my_day(self):
		booking = bookings.book(self.type.name, self.slot, visitor())
		name = frappe.db.get_value("OB Time Entry", {"reference_name": booking.name, "user": self.host})
		with self.assertRaisesRegex(frappe.ValidationError, "Reschedule from Demos so the visitor is told"):
			frappe.delete_doc("OB Time Entry", name, ignore_permissions=True)

	def test_a_per_lead_link_books_against_that_deal_and_moves_its_stage(self):
		deal = make_deal(deal_owner=self.host, status="Discovery Done")
		booking = bookings.book(self.type.name, self.slot, visitor(), reference=("CRM Deal", deal.name))
		self.assertEqual((booking.reference_doctype, booking.reference_name), ("CRM Deal", deal.name))
		self.assertEqual(frappe.db.get_value("CRM Deal", deal.name, "status"), "Demo / Process Audit")
