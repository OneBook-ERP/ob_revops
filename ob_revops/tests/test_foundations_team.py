import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.foundations.team import fix_roles, get_team, my_readiness
from ob_revops.tests.test_foundations_roles import make_user
from ob_revops.tests.test_my_day import make_salesperson


class TestTeamSetup(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def as_user(self, user, fn, *args):
		frappe.set_user(user)
		try:
			return fn(*args)
		finally:
			frappe.set_user("Administrator")

	def row(self, user, viewer=None):
		team = self.as_user(viewer or make_user("Sales Manager"), get_team)
		return next(row for row in team["users"] if row["user"] == user)

	def test_a_new_salesperson_shows_what_my_day_still_needs(self):
		seller = make_user("Sales User")
		row = self.row(seller)
		self.assertIsNone(row["employee"])
		self.assertTrue(row["sales_user"])
		self.assertFalse(row["projects_user"])
		self.assertFalse(row["ready"])

	def test_a_salesperson_with_everything_is_ready(self):
		row = self.row(make_salesperson(frappe.generate_hash(length=6)))
		self.assertTrue(row["employee"])
		self.assertTrue(row["ready"])

	def test_marketing_people_are_listed_too(self):
		marketer = make_user("Marketing User")
		self.assertFalse(self.row(marketer)["sales_user"])

	def test_people_outside_sales_and_marketing_are_not_listed(self):
		outsider = make_user("Projects User")
		team = self.as_user(make_user("Sales Manager"), get_team)
		self.assertNotIn(outsider, [row["user"] for row in team["users"]])

	def test_a_salesperson_cannot_see_the_team(self):
		with self.assertRaises(frappe.PermissionError):
			self.as_user(make_user("Sales User"), get_team)

	def test_fixing_roles_adds_the_missing_ones_and_keeps_the_rest(self):
		marketer = make_user("Marketing User")
		row = self.as_user(make_user("Sales Manager"), fix_roles, marketer)
		roles = frappe.get_roles(marketer)
		for role in ("Marketing User", "Sales User", "Projects User"):
			self.assertIn(role, roles)
		self.assertTrue(row["sales_user"] and row["projects_user"])

	def test_fixing_roles_is_for_managers_only(self):
		target = make_user("Sales User")
		with self.assertRaises(frappe.PermissionError):
			self.as_user(make_user("Sales User"), fix_roles, target)
		self.assertNotIn("Projects User", frappe.get_roles(target))

	def test_fixing_roles_refuses_someone_outside_the_team(self):
		with self.assertRaises(frappe.ValidationError):
			self.as_user(make_user("Sales Manager"), fix_roles, make_user("Projects User"))

	def test_anyone_can_ask_what_their_own_my_day_needs(self):
		seller = make_user("Sales User")
		readiness = self.as_user(seller, my_readiness)
		self.assertEqual(readiness["missing"], ["Employee record", "Projects User role"])
