from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, get_datetime, now_datetime

from ob_revops.cycle.handoff import check_handoff_slas
from ob_revops.tests.cycle_fixtures import crm_notifications, make_lead, make_user, mql_lead

OWNER = "cycle.owner@example.com"
MANAGER = "cycle.manager@example.com"


def sla_settings(hours=24):
	values = {"handoff_sla_hours": hours, "handoff_manager": MANAGER}
	return patch("ob_revops.cycle.settings.get", side_effect=lambda f: values.get(f))


def age(lead, hours):
	"""Pretend the lead became MQL `hours` ago."""
	mql_on = add_to_date(now_datetime(), hours=-hours)
	frappe.db.set_value(
		"CRM Lead", lead.name, {"mql_on": mql_on, "handoff_due_on": add_to_date(mql_on, hours=24)}
	)


class TestHandoffSla(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(OWNER)
		make_user(MANAGER, roles=("Sales Manager",))

	def test_becoming_mql_starts_the_clock_and_records_the_owner_hand_off(self):
		with sla_settings(hours=4):
			lead = mql_lead(lead_owner=OWNER)
		self.assertEqual(lead.handoff_sla, "Pending")
		self.assertEqual(get_datetime(lead.handoff_due_on), add_to_date(get_datetime(lead.mql_on), hours=4))
		self.assertTrue(lead.handed_off_on)

	def test_an_unowned_mql_is_handed_off_when_someone_takes_it(self):
		with sla_settings():
			lead = mql_lead()
			self.assertFalse(lead.handed_off_on)
			lead.lead_owner = OWNER
			lead.save(ignore_permissions=True)
		self.assertTrue(lead.handed_off_on)

	def test_contact_inside_the_window_meets_the_sla(self):
		with sla_settings():
			lead = mql_lead(lead_owner=OWNER)
			lead.status = "Connected"
			lead.save(ignore_permissions=True)
		self.assertEqual(lead.handoff_sla, "Met")
		self.assertTrue(lead.handoff_contacted_on)

	def test_a_lead_that_was_mql_before_never_starts_a_clock(self):
		lead = make_lead(icp_fit="A - Ideal", lead_temperature="Cold")
		frappe.db.set_value("CRM Lead", lead.name, {"mql": 1, "mql_on": now_datetime()})
		lead.reload()
		lead.save(ignore_permissions=True)
		self.assertFalse(lead.handoff_sla)

	def test_a_missed_window_is_breached_and_alerts_owner_and_manager(self):
		with sla_settings():
			lead = mql_lead(lead_owner=OWNER)
			age(lead, hours=30)
			check_handoff_slas()
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "handoff_sla"), "Breached")
		self.assertTrue(crm_notifications(OWNER, lead.name))
		self.assertTrue(crm_notifications(MANAGER, lead.name))

	def test_a_call_logged_in_time_meets_the_sla_at_the_hourly_check(self):
		with sla_settings():
			lead = mql_lead(lead_owner=OWNER)
			age(lead, hours=30)
			frappe.get_doc(
				{
					"doctype": "CRM Call Log",
					"id": frappe.generate_hash(length=10),
					"type": "Outgoing",
					"status": "No Answer",
					"telephony_medium": "Manual",
					"from": "+911111111111",
					"to": "+912222222222",
					"start_time": add_to_date(now_datetime(), hours=-29),
					"reference_doctype": "CRM Lead",
					"reference_docname": lead.name,
				}
			).insert(ignore_permissions=True)
			check_handoff_slas()
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "handoff_sla"), "Met")
