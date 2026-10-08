import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.sales import proposal
from ob_revops.tests.sales_fixtures import company, make_deal, make_user, move, set_settings


class TestProposal(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		company()
		set_settings(discount_approval_threshold=10)
		self.deal = make_deal(implementation_fee=300000, hosting_mrr=8000, support_amc=50000)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_a_proposal_is_a_quotation_for_the_deals_customer_with_the_value_split(self):
		name = proposal.create_proposal(self.deal.name)
		quotation = frappe.get_doc("Quotation", name)
		self.deal.reload()
		self.assertEqual(self.deal.proposal_quotation, name)
		self.assertEqual(quotation.crm_deal, self.deal.name)
		self.assertEqual(quotation.quotation_to, "Customer")
		self.assertEqual(quotation.party_name, self.deal.erpnext_customer)
		lines = {row.item_code: (row.qty, row.rate) for row in quotation.items}
		items = proposal.sales_items()
		self.assertEqual(lines[items["implementation"]], (1, 300000))
		self.assertEqual(lines[items["hosting"]], (12, 8000))
		self.assertEqual(lines[items["amc"]], (1, 50000))

	def test_a_second_proposal_replaces_the_link_but_keeps_the_customer(self):
		first = proposal.create_proposal(self.deal.name)
		customer = frappe.db.get_value("CRM Deal", self.deal.name, "erpnext_customer")
		second = proposal.create_proposal(self.deal.name)
		self.assertNotEqual(first, second)
		self.assertEqual(frappe.db.get_value("CRM Deal", self.deal.name, "erpnext_customer"), customer)

	def test_a_small_discount_needs_no_approval(self):
		proposal.create_proposal(self.deal.name, discount=5)
		self.deal.reload()
		self.assertEqual(self.deal.discount_approval, "Not Needed")
		self.assertAlmostEqual(self.deal.proposal_discount, 5, places=1)
		move(self.deal, "Ready to Close")

	def test_a_big_discount_blocks_ready_to_close_until_a_sales_manager_approves(self):
		proposal.create_proposal(self.deal.name, discount=20)
		self.deal.reload()
		self.assertEqual(self.deal.discount_approval, "Pending")
		with self.assertRaises(frappe.ValidationError):
			move(self.deal, "Ready to Close")

		frappe.set_user(make_user("rep", "Sales User"))
		with self.assertRaises(frappe.PermissionError):
			proposal.decide_discount(self.deal.name, approve=1)

		frappe.set_user(make_user("mgr", "Sales Manager", "Sales User"))
		proposal.decide_discount(self.deal.name, approve=1)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("CRM Deal", self.deal.name, "discount_approval"), "Approved")
		move(self.deal, "Ready to Close")

	def test_raising_the_discount_on_the_quotation_asks_again(self):
		name = proposal.create_proposal(self.deal.name, discount=20)
		proposal.decide_discount(self.deal.name, approve=1)
		quotation = frappe.get_doc("Quotation", name)
		quotation.additional_discount_percentage = 30
		quotation.save()
		self.assertEqual(frappe.db.get_value("CRM Deal", self.deal.name, "discount_approval"), "Pending")

	def test_a_proposal_moves_an_early_deal_to_proposal_sent(self):
		proposal.create_proposal(self.deal.name)
		self.assertEqual(frappe.db.get_value("CRM Deal", self.deal.name, "status"), "Proposal Sent")

	def test_a_deal_without_any_value_has_nothing_to_propose(self):
		empty = make_deal()
		with self.assertRaises(frappe.ValidationError):
			proposal.create_proposal(empty.name)
