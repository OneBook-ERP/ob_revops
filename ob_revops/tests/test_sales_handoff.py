import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_months, getdate, today

from ob_revops.tests.sales_fixtures import company, make_deal, make_user, move, set_settings


def make_template():
	tasks = [
		frappe.get_doc(doctype="Task", subject=f"Kickoff {frappe.generate_hash(length=4)}", is_template=1).insert(
			ignore_permissions=True
		)
		for _ in range(2)
	]
	return (
		frappe.get_doc(
			doctype="Project Template",
			name=f"Impl {frappe.generate_hash(length=5)}",
			tasks=[{"task": task.name, "subject": task.subject} for task in tasks],
		)
		.insert(ignore_permissions=True)
		.name
	)


class TestWonHandoff(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		company()
		self.template = make_template()
		set_settings(
			handoff_project_template=self.template,
			hosting_term_months=12,
			commission_base="Implementation Fee",
		)
		self.deal = make_deal(implementation_fee=200000, hosting_mrr=6000, support_amc=40000)

	def test_won_makes_the_customer_and_an_implementation_project_from_the_template(self):
		move(self.deal, "Won")
		self.deal.reload()
		self.assertTrue(self.deal.erpnext_customer)
		project = frappe.get_doc("Project", self.deal.won_project)
		self.assertEqual(project.customer, self.deal.erpnext_customer)
		self.assertEqual(project.engagement, "Client Project")
		self.assertEqual(project.project_template, self.template)
		self.assertEqual(frappe.db.count("Task", {"project": project.name}), 2)

	def test_the_hand_off_runs_once(self):
		move(self.deal, "Won")
		first = frappe.db.get_value("CRM Deal", self.deal.name, "won_project")
		move(self.deal, "Ready to Close")
		move(self.deal, "Won")
		self.deal.reload()
		self.assertEqual(self.deal.won_project, first)
		self.assertEqual(frappe.db.count("Project", {"customer": self.deal.erpnext_customer}), 1)

	def test_won_starts_hosting_and_snapshots_mrr(self):
		move(self.deal, "Won")
		self.deal.reload()
		self.assertEqual(self.deal.mrr_at_win, 6000)
		self.assertEqual(getdate(self.deal.hosting_start), getdate(today()))
		self.assertEqual(getdate(self.deal.renewal_date), getdate(add_months(today(), 12)))

	def test_won_drafts_an_unsigned_contract_for_the_customer(self):
		move(self.deal, "Won")
		self.deal.reload()
		contract = frappe.get_doc("Contract", self.deal.contract)
		self.assertEqual((contract.party_type, contract.party_name), ("Customer", self.deal.erpnext_customer))
		self.assertFalse(contract.is_signed)
		self.assertEqual((contract.document_type, contract.document_name), ("Project", self.deal.won_project))

	def test_a_partner_earns_commission_on_won(self):
		partner = frappe.get_doc(
			doctype="Sales Partner",
			partner_name=f"Partner {frappe.generate_hash(length=5)}",
			commission_rate=10,
			territory=frappe.db.get_value("Territory", {"is_group": 0}) or "All Territories",
		).insert(ignore_permissions=True)
		deal = make_deal(implementation_fee=200000, hosting_mrr=6000, referral_partner=partner.name)
		self.assertEqual(deal.commission_rate, 10)
		move(deal, "Won")
		self.assertEqual(frappe.db.get_value("CRM Deal", deal.name, "commission_amount"), 20000)

	def test_lost_books_a_win_back_task_for_the_owner(self):
		set_settings(winback_days=90)
		move(self.deal, "Lost", lost_reason="Pricing")
		self.deal.reload()
		task = frappe.get_doc("CRM Task", self.deal.winback_task)
		self.assertEqual(task.assigned_to, self.deal.deal_owner)
		self.assertEqual(getdate(task.due_date), getdate(add_days(today(), 90)))
		self.assertEqual((task.reference_doctype, task.reference_docname), ("CRM Deal", self.deal.name))
		self.deal.save(ignore_permissions=True)
		self.assertEqual(frappe.db.count("CRM Task", {"reference_docname": self.deal.name}), 1)

	def test_editing_a_deal_won_before_the_app_does_not_hand_it_off(self):
		frappe.db.set_value("CRM Deal", self.deal.name, "status", "Won")
		self.deal.reload()
		self.deal.next_step = "Send invoice"
		self.deal.save(ignore_permissions=True)
		self.assertFalse(frappe.db.get_value("CRM Deal", self.deal.name, "won_project"))

	def test_a_salesperson_without_project_rights_can_win_a_deal(self):
		user = make_user("closer", "Sales User")
		frappe.db.set_value("CRM Deal", self.deal.name, "deal_owner", user)
		frappe.share.add("CRM Deal", self.deal.name, user, read=1, write=1)
		frappe.set_user(user)
		try:
			move(self.deal, "Won")
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(frappe.db.get_value("CRM Deal", self.deal.name, "won_project"))
