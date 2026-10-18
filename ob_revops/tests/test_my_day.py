from unittest.mock import patch

import frappe
from frappe.desk.form import assign_to
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ob_projects.api.timesheets import get_day as timesheet_day, submit_day

from ob_revops.api import my_day
from ob_revops.api.my_day import complete_crm_task, get_day, schedule


def company():
	if not frappe.db.exists("Company", "_Test Company"):
		frappe.get_doc(
			doctype="Company", company_name="_Test Company", abbr="TC", default_currency="INR"
		).insert(ignore_permissions=True)
	return "_Test Company"


def make_salesperson(suffix):
	"""An Employee with the roles My Day needs: Sales User for CRM, Projects User for blocks."""
	email = f"md-{suffix}@example.com"
	user = frappe.get_doc(
		doctype="User", email=email, first_name="Day Tester", send_welcome_email=0
	).insert(ignore_permissions=True)
	user.add_roles("Sales User", "Projects User")
	if not frappe.db.exists("Gender", "Other"):
		frappe.get_doc(doctype="Gender", gender="Other").insert(ignore_permissions=True)
	frappe.get_doc(
		doctype="Employee",
		first_name="Day Tester",
		gender="Other",
		date_of_birth="1990-01-01",
		date_of_joining="2024-01-01",
		company=company(),
		status="Active",
		user_id=email,
		create_user_permission=0,
	).insert(ignore_permissions=True)
	return email


class MyDayCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.suffix = frappe.generate_hash(length=6)
		self.user = make_salesperson(self.suffix)

	def tearDown(self):
		frappe.set_user("Administrator")

	def lead(self, owner=None, **values):
		return frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Lead",
				"last_name": frappe.generate_hash(length=5),
				"lead_owner": owner or self.user,
				"source": "Cold Call",
				**values,
			}
		).insert(ignore_permissions=True)

	def deal(self, owner=None, **values):
		return frappe.get_doc(
			{"doctype": "CRM Deal", "deal_owner": owner or self.user, "source": "Cold Call", **values}
		).insert(ignore_permissions=True)

	def day(self, date=None):
		frappe.set_user(self.user)
		try:
			return get_day(date or today())
		finally:
			frappe.set_user("Administrator")

	def names(self, group, date=None):
		return [item["name"] for item in self.day(date)["groups"][group]]

	def book(self, doctype, name, date):
		frappe.get_doc(
			doctype="OB Time Entry",
			user=self.user,
			from_time=f"{date} 10:00:00",
			to_time=f"{date} 10:30:00",
			title="Booked",
			reference_doctype=doctype,
			reference_name=name,
		).insert(ignore_permissions=True)


class TestGroups(MyDayCase):
	def test_open_crm_tasks_assigned_to_me_are_listed(self):
		mine = frappe.get_doc(
			{"doctype": "CRM Task", "title": "Call back", "assigned_to": self.user, "status": "Todo", "due_date": f"{today()} 11:00:00"}
		).insert(ignore_permissions=True)
		done = frappe.get_doc(
			{"doctype": "CRM Task", "title": "Old", "assigned_to": self.user, "status": "Done"}
		).insert(ignore_permissions=True)
		names = self.names("crm_tasks")
		self.assertIn(mine.name, names)
		self.assertNotIn(done.name, names)

	def test_an_overdue_task_is_listed_even_behind_fifty_newer_ones(self):
		overdue = frappe.get_doc(
			{"doctype": "CRM Task", "title": "Old promise", "assigned_to": self.user, "status": "Todo", "due_date": f"{add_days(today(), -20)} 10:00:00"}
		).insert(ignore_permissions=True)
		for index in range(55):
			frappe.get_doc(
				{"doctype": "CRM Task", "title": f"Later {index}", "assigned_to": self.user, "status": "Todo", "due_date": f"{add_days(today(), 5)} 10:00:00"}
			).insert(ignore_permissions=True)
		self.assertEqual(self.names("crm_tasks")[0], overdue.name)

	def test_a_revisit_due_today_is_listed(self):
		lead = self.lead()
		lead.status = "Nurture"
		lead.revisit_on = today()
		lead.save(ignore_permissions=True)
		later = self.lead()
		later.status = "Nurture"
		later.revisit_on = add_days(today(), 3)
		later.save(ignore_permissions=True)
		names = self.names("follow_ups")
		self.assertIn(lead.name, names)
		self.assertNotIn(later.name, names)

	def test_stalled_deals_due_for_follow_up_are_listed(self):
		deal = self.deal()
		deal.status = "Stalled"
		deal.follow_up_on = add_days(today(), -1)
		deal.save(ignore_permissions=True)
		self.assertIn(deal.name, self.names("follow_ups"))

	def test_my_uncontacted_leads_are_listed_and_others_are_not(self):
		mine = self.lead()
		connected = self.lead(status="Connected")
		theirs = self.lead(owner="Administrator")
		names = self.names("new_leads")
		self.assertIn(mine.name, names)
		self.assertNotIn(connected.name, names)
		self.assertNotIn(theirs.name, names)

	def test_deals_closing_inside_the_window_are_listed(self):
		soon = self.deal(expected_closure_date=add_days(today(), 5))
		far = self.deal(expected_closure_date=add_days(today(), 40))
		names = self.names("closing_soon")
		self.assertIn(soon.name, names)
		self.assertNotIn(far.name, names)

	def test_project_tasks_assigned_to_me_are_listed_whatever_the_engagement(self):
		# The same list ob_projects' My Day shows, so both pages agree.
		internal = frappe.get_doc(
			doctype="Project", project_name=f"Marketing {self.suffix}", engagement="Internal"
		).insert(ignore_permissions=True)
		client = frappe.get_doc(
			doctype="Project", project_name=f"Client {self.suffix}", engagement="Client Project"
		).insert(ignore_permissions=True)
		ours = frappe.get_doc(doctype="Task", subject="Write blog", project=internal.name).insert(ignore_permissions=True)
		delivery = frappe.get_doc(doctype="Task", subject="Build report", project=client.name).insert(ignore_permissions=True)
		other = frappe.get_doc(doctype="Task", subject="Not mine", project=internal.name).insert(ignore_permissions=True)
		for task in (ours, delivery):
			assign_to.add({"assign_to": [self.user], "doctype": "Task", "name": task.name})
		names = self.names("internal_tasks")
		self.assertIn(ours.name, names)
		self.assertIn(delivery.name, names)
		self.assertNotIn(other.name, names)

	def test_ob_projects_day_hook_gets_crm_work_with_links_and_no_project_tasks(self):
		lead = self.lead()
		cards = my_day.day_cards(self.user, today())
		card = next(card for card in cards if card["name"] == lead.name)
		self.assertEqual((card["group"], card["group_label"], card["url"]), ("new_leads", "New leads to contact", f"/crm/leads/{lead.name}"))
		self.assertFalse([card for card in cards if card["doctype"] == "Task"])

	def test_a_crm_block_from_any_page_must_be_the_owners(self):
		lead = self.lead()
		block = frappe.get_doc(
			doctype="OB Time Entry", user="Administrator", from_time=f"{today()} 10:00:00", to_time=f"{today()} 10:30:00",
			reference_doctype="CRM Lead", reference_name=lead.name,
		)
		with self.assertRaises(frappe.PermissionError):
			block.insert(ignore_permissions=True)

	def test_a_lead_without_a_name_reads_as_its_organization(self):
		# CRM requires a first name on insert, but imported rows can still carry an
		# empty lead_name, so blank it the way an import would leave it.
		lead = self.lead(organization="Kaveri Agro")
		frappe.db.set_value("CRM Lead", lead.name, "lead_name", None)
		item = next(i for i in self.day()["groups"]["new_leads"] if i["name"] == lead.name)
		self.assertIn("Kaveri Agro", item["title"])
		self.assertEqual(item["route"], f"/crm/leads/{lead.name}")


	def test_a_deal_without_an_organization_link_reads_as_its_organization_name(self):
		deal = self.deal(organization_name="Pandian Foundry", expected_closure_date=add_days(today(), 2))
		item = next(i for i in self.day()["groups"]["closing_soon"] if i["name"] == deal.name)
		self.assertEqual(item["title"], "Pandian Foundry")

	def test_a_lead_with_no_name_or_organization_reads_as_its_email_then_mobile(self):
		by_email = self.lead(email=f"kaveri-{self.suffix}@example.com")
		by_mobile = self.lead(mobile_no="9876543210")
		for lead in (by_email, by_mobile):
			frappe.db.set_value("CRM Lead", lead.name, {"lead_name": None, "organization": None})
		titles = {i["name"]: i["title"] for i in self.day()["groups"]["new_leads"]}
		self.assertEqual(titles[by_email.name], f"kaveri-{self.suffix}@example.com")
		self.assertEqual(titles[by_mobile.name], "9876543210")

	def test_a_stalled_deal_due_on_the_viewed_day_is_listed(self):
		deal = self.deal()
		deal.status = "Stalled"
		deal.follow_up_on = add_days(today(), 2)
		deal.save(ignore_permissions=True)
		self.assertIn(deal.name, self.names("follow_ups", date=add_days(today(), 2)))
		self.assertNotIn(deal.name, self.names("follow_ups", date=add_days(today(), 1)))

	def test_the_group_limit_counts_only_cards_still_waiting(self):
		waiting = [self.lead() for _ in range(3)]
		for booked in (self.lead(), self.lead()):
			self.book("CRM Lead", booked.name, today())
		with patch.object(my_day, "GROUP_LIMIT", 3):
			self.assertEqual(sorted(self.names("new_leads")), sorted(lead.name for lead in waiting))

	def test_loading_the_day_costs_the_same_queries_for_two_cards_or_six(self):
		def task_on(lead):
			frappe.get_doc(
				{"doctype": "CRM Task", "title": "Call", "assigned_to": self.user, "status": "Todo",
				 "reference_doctype": "CRM Lead", "reference_docname": lead.name}
			).insert(ignore_permissions=True)

		task_on(self.lead())
		self.day()
		with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			self.day()
			few = sql.call_count
		for _ in range(2):
			task_on(self.lead())
		with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			self.day()
			self.assertEqual(sql.call_count, few)

	def test_the_day_says_which_activity_crm_time_is_logged_as(self):
		self.assertEqual(self.day()["settings"]["crm_activity_type"], "Sales")


class TestBooking(MyDayCase):
	def test_an_item_booked_today_leaves_the_column(self):
		lead = self.lead()
		self.book("CRM Lead", lead.name, today())
		self.assertNotIn(lead.name, self.names("new_leads"))
		self.assertNotIn(lead.name, self.names("carried_over"))

	def test_an_item_booked_only_on_an_earlier_day_is_carried_over(self):
		lead = self.lead()
		self.book("CRM Lead", lead.name, add_days(today(), -1))
		self.assertIn(lead.name, self.names("carried_over"))
		self.assertNotIn(lead.name, self.names("new_leads"))

	def test_viewing_tomorrow_counts_todays_booking_as_carried_over(self):
		lead = self.lead()
		self.book("CRM Lead", lead.name, today())
		self.assertIn(lead.name, self.names("carried_over", date=add_days(today(), 1)))

	def test_booked_crm_blocks_link_back_to_their_record(self):
		lead = self.lead()
		self.book("CRM Lead", lead.name, today())
		block = next(b for b in self.day()["blocks"] if b["reference_name"] == lead.name)
		self.assertEqual(block["route"], f"/crm/leads/{lead.name}")


class TestSchedule(MyDayCase):
	def as_me(self, fn, *args):
		frappe.set_user(self.user)
		try:
			return fn(*args)
		finally:
			frappe.set_user("Administrator")

	def test_booking_a_lead_makes_a_linked_sales_block(self):
		lead = self.lead()
		booked = self.as_me(schedule, "CRM Lead", lead.name, f"{today()} 09:00:00", f"{today()} 09:30:00")
		block = frappe.get_doc("OB Time Entry", booked["name"])
		self.assertEqual((block.reference_doctype, block.reference_name), ("CRM Lead", lead.name))
		self.assertEqual(block.activity_type, "Sales")
		self.assertEqual(block.user, self.user)

	def test_a_booked_lead_lands_on_the_timesheet_as_sales_time(self):
		lead = self.lead()
		self.as_me(schedule, "CRM Lead", lead.name, f"{today()} 09:00:00", f"{today()} 09:30:00")
		rows = self.as_me(timesheet_day, today())["rows"]
		self.assertEqual([(row["activity_type"], row["hours"]) for row in rows], [("Sales", 0.5)])

	def test_booking_a_lead_that_is_not_mine_is_refused(self):
		theirs = self.lead(owner="Administrator")
		with self.assertRaises(frappe.PermissionError):
			self.as_me(schedule, "CRM Lead", theirs.name, f"{today()} 09:00:00", f"{today()} 09:30:00")
		self.assertFalse(frappe.db.exists("OB Time Entry", {"reference_name": theirs.name}))

	def test_booking_on_a_submitted_day_is_refused(self):
		lead = self.lead()
		self.as_me(schedule, "CRM Lead", lead.name, f"{today()} 09:00:00", f"{today()} 09:30:00")
		self.as_me(submit_day, today())
		other = self.lead()
		with self.assertRaises(frappe.ValidationError):
			self.as_me(schedule, "CRM Lead", other.name, f"{today()} 11:00:00", f"{today()} 11:30:00")

	def test_booking_an_internal_task_goes_through_ob_projects(self):
		project = frappe.get_doc(
			doctype="Project", project_name=f"Marketing {self.suffix}", engagement="Internal"
		).insert(ignore_permissions=True)
		task = frappe.get_doc(doctype="Task", subject="Write blog", project=project.name).insert(ignore_permissions=True)
		assign_to.add({"assign_to": [self.user], "doctype": "Task", "name": task.name})
		self.as_me(schedule, "Task", task.name, f"{today()} 14:00:00", f"{today()} 15:00:00")
		self.assertEqual(str(frappe.db.get_value("Task", task.name, "planned_date")), today())

	def test_booking_a_lead_returns_the_block_as_the_day_shows_it(self):
		lead = self.lead()
		booked = self.as_me(schedule, "CRM Lead", lead.name, f"{today()} 09:00:00", f"{today()} 09:30:00")
		shown = next(b for b in self.day()["blocks"] if b["name"] == booked["name"])
		self.assertEqual(dict(booked), dict(shown))

	def test_booking_an_internal_task_returns_the_same_shape(self):
		project = frappe.get_doc(
			doctype="Project", project_name=f"Marketing {self.suffix}", engagement="Internal"
		).insert(ignore_permissions=True)
		task = frappe.get_doc(doctype="Task", subject="Write blog", project=project.name).insert(ignore_permissions=True)
		assign_to.add({"assign_to": [self.user], "doctype": "Task", "name": task.name})
		booked = self.as_me(schedule, "Task", task.name, f"{today()} 14:00:00", f"{today()} 15:00:00")
		self.assertEqual(booked["task"], task.name)
		self.assertEqual(booked["route"], f"/ob-projects/?task={task.name}")

	def test_booking_a_doctype_my_day_does_not_handle_is_refused(self):
		with self.assertRaises(frappe.PermissionError):
			self.as_me(schedule, "User", self.user, f"{today()} 09:00:00", f"{today()} 09:30:00")
		self.assertFalse(frappe.db.exists("OB Time Entry", {"reference_name": self.user}))

	def test_ticking_a_crm_task_marks_it_done(self):
		task = frappe.get_doc(
			{"doctype": "CRM Task", "title": "Send proposal", "assigned_to": self.user, "status": "Todo"}
		).insert(ignore_permissions=True)
		self.as_me(complete_crm_task, task.name)
		self.assertEqual(frappe.db.get_value("CRM Task", task.name, "status"), "Done")

	def test_ticking_someone_elses_crm_task_is_refused(self):
		task = frappe.get_doc(
			{"doctype": "CRM Task", "title": "Theirs", "assigned_to": "Administrator", "status": "Todo"}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			self.as_me(complete_crm_task, task.name)
