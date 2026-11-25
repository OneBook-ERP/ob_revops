import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.sales import partners
from ob_revops.sales.handoff import commission
from ob_revops.tests.sales_fixtures import make_deal, make_lead, make_user, set_settings


def make_sales_partner(**values):
	name = values.pop("partner_name", f"Partner {frappe.generate_hash(length=6)}")
	return partners.save_partner({"partner_name": name, **values})


class TestPartners(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		set_settings(commission_base="Implementation Fee")

	def test_a_signed_partner_lead_becomes_a_sales_partner_linked_both_ways(self):
		lead = make_lead(
			custom_lead_type="Partner", organization=f"Kumar CA {frappe.generate_hash(length=4)}"
		)
		name = partners.make_partner(lead.name, category="Enabler", profession="CA / Accountant")
		partner = frappe.get_doc("Sales Partner", name)
		self.assertEqual(
			(partner.partner_kind, partner.partner_category, partner.profession),
			("Organization", "Enabler", "CA / Accountant"),
		)
		self.assertEqual(partner.crm_lead, lead.name)
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "partner_record"), name)
		self.assertEqual(partners.make_partner(lead.name), name)

	def test_a_person_without_an_organisation_is_an_individual_partner(self):
		lead = make_lead(custom_lead_type="Partner")
		partner = frappe.get_doc("Sales Partner", partners.make_partner(lead.name))
		self.assertEqual(partner.partner_kind, "Individual")

	def test_only_partner_leads_become_partners(self):
		lead = make_lead(custom_lead_type="Client")
		with self.assertRaises(frappe.ValidationError):
			partners.make_partner(lead.name)

	def test_made_partners_leave_the_recruiting_list(self):
		lead = make_lead(custom_lead_type="Partner")
		self.assertIn(lead.name, [row.name for row in partners.get_partner_leads()])
		partners.make_partner(lead.name)
		self.assertNotIn(lead.name, [row.name for row in partners.get_partner_leads()])

	def test_the_list_shows_what_each_partner_brought_in(self):
		name = make_sales_partner(commission_rate=10, payout_basis="% of Implementation Fee")
		make_lead(referral_partner=name)
		make_deal(referral_partner=name, implementation_fee=300000)
		won = make_deal(referral_partner=name, implementation_fee=200000)
		# The win's own side effects (customer, project) are sales.handoff's tests.
		frappe.db.set_value("CRM Deal", won.name, {"status": "Won", "commission_amount": 20000})
		row = next(row for row in partners.get_partners() if row.name == name)
		self.assertEqual((row.leads, row.deals, row.won), (1, 2, 1))
		self.assertEqual(row.won_value, frappe.db.get_value("CRM Deal", won.name, "deal_value"))
		self.assertEqual(row.commission, 20000)

	def test_people_without_a_manager_role_see_no_money(self):
		name = make_sales_partner(commission_rate=10)
		frappe.set_user(make_user("partner-rep", "Sales User"))
		try:
			row = next(row for row in partners.get_partners() if row.name == name)
			self.assertIsNone(row.commission)
			self.assertIsNone(row.commission_rate)
		finally:
			frappe.set_user("Administrator")


	def test_a_sales_user_is_not_offered_partner_creation(self):
		frappe.set_user(make_user("partner-viewer", "Sales User"))
		try:
			self.assertFalse(partners.get_options()["can_create"])
			self.assertFalse(partners.can_create())
		finally:
			frappe.set_user("Administrator")

	def test_a_sales_manager_is_offered_partner_creation(self):
		frappe.set_user(make_user("partner-manager", "Sales Manager"))
		try:
			self.assertTrue(partners.can_create())
		finally:
			frappe.set_user("Administrator")

	def test_a_partner_lead_is_never_converted_to_a_deal(self):
		lead = make_lead(custom_lead_type="Partner")
		with self.assertRaises(frappe.ValidationError):
			make_deal(lead=lead.name)

	def test_a_client_lead_still_converts_to_a_deal(self):
		lead = make_lead(custom_lead_type="Client")
		self.assertTrue(make_deal(lead=lead.name).name)


class TestPartnerCommission(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		set_settings(commission_base="Implementation Fee")

	def deal(self, **partner_terms):
		name = make_sales_partner(**partner_terms)
		return frappe._dict(
			referral_partner=name,
			commission_rate=partner_terms.get("commission_rate", 0),
			implementation_fee=200000,
			deal_value=500000,
		)

	def test_an_enabler_is_never_paid(self):
		self.assertEqual(commission(self.deal(payout_basis="None", commission_rate=10)), 0)

	def test_a_fixed_payout_is_the_same_on_every_deal(self):
		self.assertEqual(commission(self.deal(payout_basis="Fixed per Deal", payout_amount=15000)), 15000)

	def test_a_first_year_payout_is_a_share_of_the_deal_value(self):
		self.assertEqual(
			commission(self.deal(payout_basis="% of First-Year Value", commission_rate=5)), 25000
		)

	def test_a_partner_without_terms_uses_the_settings_base(self):
		self.assertEqual(commission(self.deal(commission_rate=10)), 20000)
