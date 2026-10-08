import frappe
from frappe.utils import add_days, add_to_date, get_datetime, getdate, now_datetime, today

from ob_revops.tasks.manager import get_queue
from ob_revops.tasks.team import get_team_view
from ob_revops.tasks.week import get_week, week_start
from ob_revops.tests.test_my_day import MyDayCase, make_salesperson


def block(user, day, start="10:00", end="12:00", **values):
	return frappe.get_doc(
		doctype="OB Time Entry",
		user=user,
		from_time=f"{day} {start}:00",
		to_time=f"{day} {end}:00",
		title="Booked",
		**values,
	).insert(ignore_permissions=True)


def crm_task(user, due, **values):
	return frappe.get_doc(
		{"doctype": "CRM Task", "title": "Call", "status": "Todo", "assigned_to": user, "due_date": due, **values}
	).insert(ignore_permissions=True)


class TestWeek(MyDayCase):
	def test_week_starts_on_monday(self):
		self.assertEqual(getdate(week_start("2026-10-08")).weekday(), 0)

	def test_week_puts_blocks_and_due_tasks_on_their_days(self):
		monday = week_start(today())
		block(self.user, add_days(monday, 1))
		crm_task(self.user, f"{add_days(monday, 2)} 15:00:00", title="Wednesday call")
		frappe.set_user(self.user)
		week = get_week(today())
		frappe.set_user("Administrator")
		days = {day["date"]: day for day in week["days"]}
		self.assertEqual(len(week["days"]), 7)
		self.assertEqual(days[str(add_days(monday, 1))]["booked_minutes"], 120)
		self.assertEqual([t["title"] for t in days[str(add_days(monday, 2))]["tasks"]], ["Wednesday call"])


class TestTeamView(MyDayCase):
	def test_team_day_shows_booked_time_against_capacity_and_crm_load(self):
		# A Monday, so the day has capacity whatever today is.
		monday = week_start(today())
		block(self.user, monday)
		crm_task(self.user, add_to_date(now_datetime(), hours=-5))
		view = get_team_view(monday)
		me = next(person for person in view["people"] if person["user"] == self.user)
		self.assertEqual(me["days"][0]["booked_minutes"], 120)
		self.assertGreater(me["days"][0]["capacity_minutes"], 0)
		self.assertEqual(me["crm_overdue"], 1)

	def test_team_week_spans_seven_days(self):
		view = get_team_view(week_start(today()), days=7)
		self.assertEqual(len(view["dates"]), 7)


class TestManagerQueue(MyDayCase):
	def setUp(self):
		super().setUp()
		self.manager = make_salesperson(frappe.generate_hash(length=6))
		frappe.get_doc("User", self.manager).add_roles("Sales Manager")

	def queue_for(self, rep):
		frappe.set_user(self.manager)
		try:
			return next((row for row in get_queue()["reps"] if row["user"] == rep), None)
		finally:
			frappe.set_user("Administrator")

	def test_a_rep_cannot_open_the_manager_queue(self):
		frappe.set_user(self.user)
		with self.assertRaises(frappe.PermissionError):
			get_queue()

	def test_overdue_tasks_are_listed_by_rep(self):
		task = crm_task(self.user, add_to_date(now_datetime(), hours=-5))
		self.assertIn(task.name, [row["name"] for row in self.queue_for(self.user)["overdue_tasks"]])

	def test_stalled_deals_are_listed(self):
		deal = self.deal(status="Stalled", follow_up_on=add_days(today(), 3))
		self.assertIn(deal.name, [row["name"] for row in self.queue_for(self.user)["stalled_deals"]])

	def test_leads_without_a_next_step_are_listed_until_one_is_booked(self):
		lead = self.lead()
		self.assertIn(lead.name, [row["name"] for row in self.queue_for(self.user)["no_next_step"]])
		crm_task(self.user, add_days(today(), 1), reference_doctype="CRM Lead", reference_docname=lead.name)
		row = self.queue_for(self.user)
		self.assertNotIn(lead.name, [r["name"] for r in (row or {}).get("no_next_step", [])])
