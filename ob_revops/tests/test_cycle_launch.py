from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.cycle.launch import create_launch_checklist, launch_tasks
from ob_revops.tests.cycle_fixtures import make_campaign
from ob_revops.tests.test_my_day import company

CHECKLIST = "Landing page live\nTracking firing"


def launch_project():
	name = "Launch Test Project"
	found = frappe.db.get_value("Project", {"project_name": name})
	if found:
		return found
	return frappe.get_doc(doctype="Project", project_name=name, company=company(), engagement="Internal").insert(ignore_permissions=True).name


def checklist_settings():
	values = {"launch_checklist": CHECKLIST, "marketing_project": launch_project()}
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
		self.assertEqual({task.project for task in tasks}, {launch_project()})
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
