import frappe
from frappe.tests import IntegrationTestCase

from ob_revops import setup as core_setup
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


class TestDataTab(IntegrationTestCase):
	def test_the_data_tab_gets_the_revops_sections_once(self):
		layout = [{"name": "details", "columns": [{"name": "c", "fields": ["organization", "source"]}]}]
		sections = [*core_setup.DATA_SECTIONS["CRM Lead"], core_setup.TOUCH_SECTION]
		self.assertTrue(core_setup.add_sections(layout, sections))
		self.assertFalse(core_setup.add_sections(layout, sections))
		names = [section["name"] for section in layout]
		self.assertEqual(names, ["details", "revops_section", "revops_contact_section", "revops_touch_section"])

	def test_fields_the_layout_already_shows_are_not_repeated(self):
		layout = [{"name": "details", "columns": [{"name": "c", "fields": ["icp_fit", "offer"]}]}]
		core_setup.add_sections(layout, core_setup.DATA_SECTIONS["CRM Lead"])
		fields = [field for section in layout for column in section["columns"] for field in column["fields"]]
		self.assertEqual(fields.count("icp_fit"), 1)
		self.assertEqual(fields.count("offer"), 1)

	def test_tabbed_layouts_get_the_sections_on_their_last_tab(self):
		layout = [{"name": "one", "sections": []}, {"name": "two", "sections": []}]
		core_setup.add_sections(layout, [core_setup.TOUCH_SECTION])
		self.assertEqual((layout[0]["sections"], layout[1]["sections"][0]["name"]), ([], "revops_touch_section"))


class TestQuickEntry(IntegrationTestCase):
	def test_a_tabbed_quick_entry_gets_the_offer_after_the_source(self):
		layout = [{"name": "tab", "sections": [{"name": "s", "columns": [{"name": "c", "fields": ["lead_owner", "source", "status"]}]}]}]
		self.assertTrue(core_setup.add_fields(layout, core_setup.QUICK_ENTRY_FIELDS["CRM Lead-Quick Entry"]))
		self.assertEqual(layout[0]["sections"][0]["columns"][0]["fields"], ["lead_owner", "source", "offer", "status"])
