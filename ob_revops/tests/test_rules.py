from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ob_revops.setup import apply_model


def make_lead(**values):
	lead = frappe.get_doc(
		{
			"doctype": "CRM Lead",
			"first_name": "Revops",
			"last_name": frappe.generate_hash(length=6),
			**values,
		}
	)
	return lead.insert(ignore_permissions=True)


def as_person():
	"""Save as a signed-in person would, not as a sync or background job."""
	return patch("ob_revops.rules.is_interactive", return_value=True)


class TestLeadRules(IntegrationTestCase):
	def test_a_person_cannot_save_a_lead_without_a_source(self):
		with as_person(), self.assertRaises(frappe.ValidationError):
			make_lead()

	def test_a_lead_from_a_sync_is_filed_unattributed_instead_of_refused(self):
		lead = make_lead()
		self.assertEqual(lead.source, "Unattributed")

	def test_an_inbound_lead_needs_an_offer(self):
		with as_person(), self.assertRaises(frappe.ValidationError):
			make_lead(source="Website - Unattributed")
		with as_person():
			lead = make_lead(source="Website - Unattributed", offer="Demo Request")
		self.assertEqual(lead.offer, "Demo Request")

	def test_an_outbound_lead_needs_no_offer(self):
		with as_person():
			lead = make_lead(source="Cold Call")
		self.assertFalse(lead.offer)

	def test_facebook_sync_leads_land_as_meta_ads_with_the_lead_form_offer(self):
		lead = make_lead(source="Facebook")
		self.assertEqual((lead.source, lead.offer), ("Meta Ads", "Meta Lead Form"))

	def test_the_offer_sets_intent_when_none_was_given(self):
		lead = make_lead(source="Website - Unattributed", offer="Free Trial")
		self.assertEqual(lead.lead_temperature, "Hot")

	def test_icp_fit_comes_from_the_first_matching_rule(self):
		lead = make_lead(source="Cold Call", industry="Manufacturing", no_of_employees="51-200")
		self.assertEqual(lead.icp_fit, "A - Ideal")
		small = make_lead(source="Cold Call", industry="Manufacturing", no_of_employees="1-10")
		self.assertEqual(small.icp_fit, "B - Good")

	def test_a_fit_set_by_hand_is_never_overwritten(self):
		lead = make_lead(source="Cold Call", industry="Manufacturing", icp_fit="X - Not ICP")
		self.assertEqual(lead.icp_fit, "X - Not ICP")

	def test_mql_is_stamped_once_and_kept_after_disqualifying(self):
		lead = make_lead(source="Cold Call", icp_fit="B - Good", lead_temperature="Warm")
		self.assertTrue(lead.mql)
		stamped = lead.mql_on
		lead.status = "Disqualified"
		lead.lost_reason = "Not ICP"
		lead.save(ignore_permissions=True)
		self.assertTrue(lead.mql)
		self.assertEqual(lead.mql_on, stamped)

	def test_a_cold_lead_is_not_an_mql(self):
		lead = make_lead(source="Cold Call", icp_fit="A - Ideal", lead_temperature="Cold")
		self.assertFalse(lead.mql)

	def test_qualifying_by_hand_needs_an_icp_fit(self):
		lead = make_lead(source="Cold Call", industry="Banking")
		lead.status = "Qualified"
		with self.assertRaises(frappe.ValidationError):
			lead.save(ignore_permissions=True)

	def test_nurture_gets_a_revisit_date(self):
		lead = make_lead(source="Cold Call")
		lead.status = "Nurture"
		lead.save(ignore_permissions=True)
		self.assertEqual(str(lead.revisit_on), add_days(today(), 30))

	def test_old_leads_without_an_offer_can_still_be_edited(self):
		lead = make_lead(source="Website - Unattributed")
		lead.job_title = "Owner"
		with as_person():
			lead.save(ignore_permissions=True)


class TestDealRules(IntegrationTestCase):
	def test_value_split_fills_first_year_value(self):
		deal = frappe.get_doc(
			{
				"doctype": "CRM Deal",
				"source": "Cold Call",
				"implementation_fee": 300000,
				"hosting_mrr": 10000,
				"support_amc": 50000,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(deal.deal_value, 470000)
		self.assertEqual(deal.expected_deal_value, 470000)

	def test_stalled_deals_get_a_follow_up_date(self):
		deal = frappe.get_doc({"doctype": "CRM Deal", "source": "Cold Call"}).insert(ignore_permissions=True)
		deal.status = "Stalled"
		deal.save(ignore_permissions=True)
		self.assertEqual(str(deal.follow_up_on), add_days(today(), 14))

	def test_converting_a_lead_carries_attribution_to_the_deal(self):
		from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

		lead = make_lead(
			source="Google Ads",
			offer="Demo Request",
			utm_campaign="erp-manufacturing",
			gclid="abc123",
			icp_fit="A - Ideal",
			email=f"{frappe.generate_hash(length=8)}@example.com",
		)
		deal = frappe.get_doc("CRM Deal", convert_to_deal(lead.name))
		self.assertEqual(
			(deal.source, deal.offer, deal.utm_campaign, deal.gclid, deal.icp_fit),
			("Google Ads", "Demo Request", "erp-manufacturing", "abc123", "A - Ideal"),
		)


class TestMapping(IntegrationTestCase):
	def test_atom_statuses_and_sources_move_onto_the_model(self):
		for name, status_type in (("Maybe - ICP Less Indent", "Ongoing"), ("Junk - Don't Touch", "Lost")):
			if not frappe.db.exists("CRM Lead Status", name):
				frappe.get_doc({"doctype": "CRM Lead Status", "lead_status": name, "type": status_type}).insert()
		for name in ("Process Audit", "Linkedin Outreach"):
			if not frappe.db.exists("CRM Lead Source", name):
				frappe.get_doc({"doctype": "CRM Lead Source", "source_name": name}).insert()

		maybe = make_lead(source="Process Audit")
		frappe.db.set_value("CRM Lead", maybe.name, "status", "Maybe - ICP Less Indent")
		junk = make_lead(source="Linkedin Outreach")
		frappe.db.set_value("CRM Lead", junk.name, {"status": "Junk - Don't Touch", "lost_reason": None})
		unsourced = make_lead()
		frappe.db.set_value("CRM Lead", unsourced.name, "source", None)

		apply_model()

		maybe.reload()
		self.assertEqual(
			(maybe.status, maybe.icp_fit, maybe.lead_temperature, maybe.source, maybe.offer),
			("Nurture", "C - Weak", "Cold", "Website - Unattributed", "Process Audit"),
		)
		junk.reload()
		self.assertEqual(
			(junk.status, junk.lost_reason, junk.source),
			("Disqualified", "Junk / Invalid Contact", "LinkedIn Outreach"),
		)
		self.assertEqual(frappe.db.get_value("CRM Lead", unsourced.name, "source"), "Unattributed")
		self.assertFalse(frappe.db.exists("CRM Lead Status", "Maybe - ICP Less Indent"))
		self.assertFalse(frappe.db.exists("CRM Lead Source", "Process Audit"))

	def test_running_the_mapping_twice_changes_nothing(self):
		apply_model()
		before = frappe.get_all("CRM Lead Status", fields=["name", "type", "position"], order_by="name")
		apply_model()
		after = frappe.get_all("CRM Lead Status", fields=["name", "type", "position"], order_by="name")
		self.assertEqual(before, after)
