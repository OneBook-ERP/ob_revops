import frappe
from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeat
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from ob_revops.tasks.constants import INTERNAL_PROJECTS, MARKETING_TASK_TYPES
from ob_revops.tasks.marketing import (
	campaign_tasks,
	create_task,
	ensure_marketing_setup,
	get_board,
	make_recurring,
)
from ob_revops.tests.test_my_day import company, make_salesperson


def campaign(name=None):
	name = name or f"Campaign {frappe.generate_hash(length=5)}"
	return frappe.get_doc(doctype="UTM Campaign", name=name, campaign_name=name).insert(ignore_permissions=True).name


class MarketingCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		company()
		ensure_marketing_setup()
		self.marketer = make_salesperson(frappe.generate_hash(length=6))
		self.project = frappe.db.get_value("Project", {"project_name": "Marketing – Content"})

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
	def test_setup_makes_internal_projects_per_function(self):
		for name in INTERNAL_PROJECTS:
			self.assertEqual(frappe.db.get_value("Project", {"project_name": name}, "engagement"), "Internal")

	def test_setup_makes_marketing_task_types(self):
		for name in MARKETING_TASK_TYPES:
			self.assertTrue(frappe.db.exists("Task Type", name))

	def test_setup_runs_twice_without_duplicates(self):
		ensure_marketing_setup()
		self.assertEqual(frappe.db.count("Project", {"project_name": "Marketing – Paid"}), 1)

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

	def test_board_filters_by_campaign(self):
		mine, other = campaign(), campaign()
		wanted = self.as_marketer(create_task, "For this campaign", self.project, campaign=mine)
		unwanted = self.as_marketer(create_task, "For another", self.project, campaign=other)
		board = self.as_marketer(get_board, campaign=mine)
		names = self.column(board, "todo")
		self.assertIn(wanted["name"], names)
		self.assertNotIn(unwanted["name"], names)

	def test_board_filters_by_owner(self):
		someone_else = make_salesperson(frappe.generate_hash(length=6))
		mine = self.as_marketer(create_task, "Mine", self.project, assignee=self.marketer)
		theirs = self.as_marketer(create_task, "Theirs", self.project, assignee=someone_else)
		names = self.column(self.as_marketer(get_board, owner=self.marketer), "todo")
		self.assertIn(mine["name"], names)
		self.assertNotIn(theirs["name"], names)

	def test_board_shows_only_internal_projects(self):
		client_project = frappe.get_doc(
			doctype="Project", project_name=f"Client {frappe.generate_hash(length=4)}", company=company(), engagement="Client Project"
		).insert(ignore_permissions=True)
		task = frappe.get_doc(doctype="Task", subject="Client work", project=client_project.name).insert(ignore_permissions=True)
		board = self.as_marketer(get_board)
		self.assertNotIn(task.name, self.column(board, "todo"))

	def test_status_filter_keeps_one_column(self):
		self.as_marketer(create_task, "Anything", self.project)
		board = self.as_marketer(get_board, status="done")
		self.assertEqual(self.column(board, "todo"), [])

	def test_tasks_only_go_on_internal_projects(self):
		client_project = frappe.get_doc(
			doctype="Project", project_name=f"Client {frappe.generate_hash(length=4)}", company=company(), engagement="Client Project"
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			self.as_marketer(create_task, "Wrong place", client_project.name)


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
