import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.marketing import setup


class TestFormLayouts(IntegrationTestCase):
	def test_heard_about_us_and_consent_go_in_after_their_anchor(self):
		layout = [{"name": "s", "columns": [{"name": "c", "fields": ["offer", "campaign", "mql"]}]}]
		self.assertTrue(setup.add_fields(layout, setup.LAYOUT_FIELDS["CRM Lead-Side Panel"]))
		self.assertEqual(layout[0]["columns"][0]["fields"], ["offer", "campaign", "heard_about_us", "marketing_consent", "mql"])

	def test_tabbed_layouts_are_searched_too_and_nothing_is_added_twice(self):
		layout = [{"name": "tab", "sections": [{"name": "s", "columns": [{"name": "c", "fields": ["offer"]}]}]}]
		setup.add_fields(layout, setup.LAYOUT_FIELDS["CRM Lead-Quick Entry"])
		self.assertFalse(setup.add_fields(layout, setup.LAYOUT_FIELDS["CRM Lead-Quick Entry"]))
		self.assertEqual(layout[0]["sections"][0]["columns"][0]["fields"], ["offer", "heard_about_us", "marketing_consent"])

	def test_a_layout_without_the_anchor_is_left_alone(self):
		layout = [{"name": "s", "columns": [{"name": "c", "fields": ["email"]}]}]
		self.assertFalse(setup.add_fields(layout, setup.LAYOUT_FIELDS["CRM Lead-Side Panel"]))
