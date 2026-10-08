from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.cycle.launch import MARKETING_PROJECT_NAME, create_launch_checklist, launch_tasks
from ob_revops.tests.cycle_fixtures import make_campaign

CHECKLIST = "Landing page live\nTracking firing"


def checklist_settings():
	values = {"launch_checklist": CHECKLIST}
	return patch("ob_revops.cycle.settings.get", side_effect=lambda f: values.get(f))


class TestLaunchChecklist(IntegrationTestCase):
	def test_the_checklist_becomes_tasks_in_the_marketing_project_linked_to_the_campaign(self):
		campaign = make_campaign()
		with checklist_settings():
			create_launch_checklist(campaign.name)
		tasks = frappe.get_all(
			"Task",
			filters={"context_doctype": "UTM Campaign", "context_record": campaign.name},
			fields=["subject", "project"],
		)
		self.assertEqual(len(tasks), 2)
		project = frappe.db.get_value("Project", tasks[0].project, ["project_name", "engagement"], as_dict=True)
		self.assertEqual((project.project_name, project.engagement), (MARKETING_PROJECT_NAME, "Internal"))
		self.assertTrue(any("Landing page live" in t.subject for t in tasks))

	def test_making_the_checklist_twice_makes_it_once(self):
		campaign = make_campaign()
		with checklist_settings():
			create_launch_checklist(campaign.name)
			create_launch_checklist(campaign.name)
		self.assertEqual(len(launch_tasks(campaign.name)), 2)

	def test_going_live_makes_the_checklist(self):
		if not frappe.get_meta("UTM Campaign").has_field("campaign_status"):
			self.skipTest("campaign_status is the marketing area's and not built yet")
		campaign = make_campaign(campaign_status="Planned")
		with checklist_settings():
			campaign.campaign_status = "Live"
			campaign.save(ignore_permissions=True)
		self.assertEqual(len(launch_tasks(campaign.name)), 2)
