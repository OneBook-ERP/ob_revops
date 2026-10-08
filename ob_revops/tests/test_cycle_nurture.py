from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from ob_revops.cycle.nurture import flag_overdue_nurture, flag_untouched_leads, get_nurture_queue
from ob_revops.tests.cycle_fixtures import crm_notifications, make_lead, make_user

OWNER = "cycle.nurture@example.com"


def untouched_for(lead, days):
	frappe.db.sql(
		"update `tabCRM Lead` set modified = %s where name = %s", (add_days(today(), -days), lead.name)
	)


def reengage_after(days=14):
	return patch("ob_revops.cycle.settings.get", side_effect=lambda f: {"reengage_after_days": days}.get(f))


class TestReengagement(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(OWNER)

	def test_an_open_lead_left_alone_comes_back_to_its_owner_today(self):
		lead = make_lead(lead_owner=OWNER, status="Attempting Contact")
		untouched_for(lead, 20)
		with reengage_after(14):
			flag_untouched_leads()
		self.assertEqual(getdate(frappe.db.get_value("CRM Lead", lead.name, "revisit_on")), getdate(today()))
		self.assertTrue(crm_notifications(OWNER, lead.name))

	def test_a_recently_touched_lead_is_left_alone(self):
		lead = make_lead(lead_owner=OWNER)
		untouched_for(lead, 3)
		with reengage_after(14):
			flag_untouched_leads()
		self.assertFalse(frappe.db.get_value("CRM Lead", lead.name, "revisit_on"))

	def test_a_note_counts_as_a_touch(self):
		lead = make_lead(lead_owner=OWNER)
		untouched_for(lead, 20)
		frappe.get_doc(
			{"doctype": "FCRM Note", "title": "Spoke", "reference_doctype": "CRM Lead", "reference_docname": lead.name}
		).insert(ignore_permissions=True)
		with reengage_after(14):
			flag_untouched_leads()
		self.assertFalse(frappe.db.get_value("CRM Lead", lead.name, "revisit_on"))

	def test_a_lead_with_a_revisit_planned_after_its_last_touch_is_not_flagged(self):
		lead = make_lead(lead_owner=OWNER)
		untouched_for(lead, 20)
		planned = add_days(today(), 5)
		frappe.db.set_value("CRM Lead", lead.name, "revisit_on", planned, update_modified=False)
		with reengage_after(14):
			flag_untouched_leads()
		self.assertEqual(getdate(frappe.db.get_value("CRM Lead", lead.name, "revisit_on")), getdate(planned))
		self.assertFalse(crm_notifications(OWNER, lead.name))

	def test_a_nurture_lead_past_its_revisit_is_flagged_to_its_owner(self):
		lead = make_lead(lead_owner=OWNER, status="Nurture", revisit_on=add_days(today(), -3))
		flag_overdue_nurture()
		self.assertTrue(crm_notifications(OWNER, lead.name))
		queue = get_nurture_queue()
		self.assertIn(lead.name, {row["name"] for row in queue["overdue_nurture"]})
