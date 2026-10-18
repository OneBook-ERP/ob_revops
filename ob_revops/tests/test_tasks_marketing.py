import frappe
from unittest.mock import patch

from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeat
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from ob_revops.tasks.constants import MARKETING_TASK_TYPES
from ob_revops.tasks.marketing import (
	campaign_tasks,
	create_task,
	ensure_marketing_setup,
	get_task_options,
	make_recurring,
)
from ob_revops.tasks.projects import create_crm_project
from ob_revops.tests.test_my_day import company, make_salesperson


def campaign(name=None):
	name = name or f"Campaign {frappe.generate_hash(length=5)}"
	return frappe.get_doc(doctype="UTM Campaign", name=name, campaign_name=name).insert(ignore_permissions=True).name


def shared_team():
	name = "RevOps Test Team"
	if not frappe.db.exists("OB Team", name):
		frappe.get_doc(doctype="OB Team", team_name=name).insert(ignore_permissions=True)
	return name


def project(team):
	return frappe.get_doc(
		doctype="Project", project_name=f"Work {frappe.generate_hash(length=5)}", company=company(), engagement="Internal", ob_team=team
	).insert(ignore_permissions=True).name


class MarketingCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		company()
		ensure_marketing_setup()
		self.marketer = make_salesperson(frappe.generate_hash(length=6))
		self.team = shared_team()
		sharing = patch("ob_revops.tasks.projects.shared_teams", return_value=[self.team])
		sharing.start()
		self.addCleanup(sharing.stop)
		self.project = project(team=self.team)

	def tearDown(self):
		frappe.set_user("Administrator")

	def as_marketer(self, fn, *args, **kwargs):
		frappe.set_user(self.marketer)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def column(self, board, key):
		return [task.name for task in next(c for c in board["columns"] if c["key"] == key)["tasks"]]


class TestSetup(MarketingCase):
	def test_setup_makes_marketing_task_types(self):
		for name in MARKETING_TASK_TYPES:
			self.assertTrue(frappe.db.exists("Task Type", name))

	def test_setup_runs_twice_without_duplicates(self):
		ensure_marketing_setup()
		self.assertEqual(frappe.db.count("Task Type", {"name": "Content"}), 1)

	def test_tasks_can_repeat_and_copies_start_fresh(self):
		meta = frappe.get_meta("Task")
		self.assertTrue(meta.allow_auto_repeat)
		for fieldname in ("cycle_status", "bounce_count", "last_rejection_reason", "planned_date"):
			self.assertTrue(meta.get_field(fieldname).no_copy, fieldname)


class TestBoard(MarketingCase):
	def test_a_task_made_from_a_campaign_is_linked_to_it(self):
		launch = campaign()
		card = self.as_marketer(create_task, "Write launch post", self.project, campaign=launch, task_type="Content")
		task = frappe.get_doc("Task", card["name"])
		self.assertEqual((task.context_doctype, task.context_record, task.task_type), ("UTM Campaign", launch, "Content"))
		self.assertEqual([row["name"] for row in campaign_tasks(launch)], [task.name])

	def test_the_dialog_offers_open_projects_of_shared_teams_only(self):
		other = project(team=None)
		offered = [row["value"] for row in self.as_marketer(get_task_options)["projects"]]
		self.assertIn(self.project, offered)
		self.assertNotIn(other, offered)

	def test_tasks_only_go_on_projects_of_shared_teams(self):
		with self.assertRaises(frappe.ValidationError):
			self.as_marketer(create_task, "Wrong place", project(team=None))

	def test_a_project_made_from_crm_is_internal_and_on_the_shared_team(self):
		made = self.as_marketer(create_crm_project, f"Diwali {frappe.generate_hash(length=4)}", self.team)
		values = frappe.db.get_value("Project", made["value"], ["engagement", "ob_team"], as_dict=True)
		self.assertEqual((values.engagement, values.ob_team), ("Internal", self.team))
		with self.assertRaises(frappe.ValidationError):
			self.as_marketer(create_crm_project, "Elsewhere", "Not A Shared Team")


class TestRecurring(MarketingCase):
	def test_a_repeated_task_arrives_fresh_assigned_and_due_later(self):
		card = self.as_marketer(
			create_task, "Weekly SEO report", self.project, task_type="SEO", assignee=self.marketer,
			exp_end_date=add_days(today(), 2),
		)
		template = frappe.get_doc("Task", card["name"])
		frappe.db.set_value("Task", template.name, {"bounce_count": 2, "cycle_status": "In Progress"})
		repeat = make_recurring(template.name, "Weekly")
		auto_repeat: AutoRepeat = frappe.get_doc("Auto Repeat", repeat)
		copy = auto_repeat.make_new_document([self.marketer])
		copy.reload()
		self.assertEqual((copy.cycle_status, copy.bounce_count), ("Created", 0))
		self.assertEqual(copy.subject, "Weekly SEO report")
		self.assertTrue(frappe.db.exists("ToDo", {"reference_type": "Task", "reference_name": copy.name, "allocated_to": self.marketer, "status": "Open"}))
		self.assertGreaterEqual(getdate(copy.exp_end_date), getdate(today()))
