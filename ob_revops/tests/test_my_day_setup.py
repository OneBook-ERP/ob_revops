from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from ob_revops import setup
from ob_revops.setup import ensure_activity_type


class TestMyDaySetup(IntegrationTestCase):
	def test_time_entries_can_point_at_a_crm_record(self):
		meta = frappe.get_meta("OB Time Entry")
		self.assertEqual(meta.get_field("reference_doctype").fieldtype, "Link")
		self.assertEqual(meta.get_field("reference_name").options, "reference_doctype")

	def test_crm_time_has_an_activity_type_to_land_on(self):
		self.assertEqual(ensure_activity_type(), "Sales")
		self.assertTrue(frappe.db.exists("Activity Type", "Sales"))

	def test_my_day_settings_have_their_defaults(self):
		settings = frappe.get_single("FCRM Settings")
		self.assertEqual(settings.crm_activity_type, "Sales")
		self.assertEqual(settings.closing_window_days, 14)

	def test_my_day_lives_in_the_sidebar_not_the_user_menu(self):
		# An earlier build put My Day in CRM's user menu; the sidebar replaced it.
		routes = [row.route for row in frappe.get_single("FCRM Settings").dropdown_items]
		self.assertNotIn("/revops/my-day", routes)

	def test_migrate_drops_the_retired_menu_item_without_resyncing_crms_menu(self):
		settings = frappe.get_single("FCRM Settings")
		settings.append("dropdown_items", {"name1": "ob_revops_my_day", "label": "My Day", "route": "/revops/my-day"})
		settings.save(ignore_permissions=True)
		# The menu hook is gone; CRM syncs its own menu in its own after_migrate.
		with patch(
			"crm.fcrm.doctype.fcrm_settings.fcrm_settings.sync_table",
			side_effect=AssertionError("CRM's menu sync was called"),
		):
			setup.drop_retired_menu_items()
		self.assertFalse(frappe.db.exists("CRM Dropdown Item", {"name1": "ob_revops_my_day"}))
