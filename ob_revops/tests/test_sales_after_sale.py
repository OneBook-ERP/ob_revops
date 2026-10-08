import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_months, getdate, today

from ob_revops.sales import after_sale
from ob_revops.tests.sales_fixtures import company, make_deal, move, set_settings


class TestAfterTheSale(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		company()
		set_settings(renewal_notice_days=30, hosting_term_months=12)
		self.deal = move(make_deal(implementation_fee=100000, hosting_mrr=5000), "Won")

	def test_a_renewal_task_is_booked_once_inside_the_notice_window(self):
		frappe.db.set_value("CRM Deal", self.deal.name, "renewal_date", add_days(today(), 20))
		after_sale.book_renewal_tasks()
		after_sale.book_renewal_tasks()
		task = frappe.db.get_value("CRM Deal", self.deal.name, "renewal_task")
		self.assertTrue(task)
		self.assertEqual(frappe.db.count("CRM Task", {"reference_docname": self.deal.name, "name": task}), 1)

	def test_no_renewal_task_far_from_renewal_or_after_churn(self):
		after_sale.book_renewal_tasks()
		self.assertFalse(frappe.db.get_value("CRM Deal", self.deal.name, "renewal_task"))
		frappe.db.set_value("CRM Deal", self.deal.name, "renewal_date", add_days(today(), 5))
		after_sale.mark_churned(self.deal.name, "Moved to Tally Prime")
		after_sale.book_renewal_tasks()
		self.assertFalse(frappe.db.get_value("CRM Deal", self.deal.name, "renewal_task"))

	def test_renewing_moves_the_date_one_term_and_clears_the_task(self):
		renewal = frappe.db.get_value("CRM Deal", self.deal.name, "renewal_date")
		frappe.db.set_value("CRM Deal", self.deal.name, "renewal_task", "x")
		after_sale.mark_renewed(self.deal.name)
		values = frappe.db.get_value("CRM Deal", self.deal.name, ["renewal_date", "renewal_task"], as_dict=True)
		self.assertEqual(getdate(values.renewal_date), getdate(add_months(renewal, 12)))
		self.assertFalse(values.renewal_task)

	def test_an_expansion_deal_belongs_to_the_same_customer_and_counts_toward_nrr(self):
		customer = frappe.db.get_value("CRM Deal", self.deal.name, "erpnext_customer")
		name = after_sale.create_expansion(self.deal.name)
		upsell = frappe.get_doc("CRM Deal", name)
		self.assertEqual(
			(upsell.source, upsell.expansion_of, upsell.erpnext_customer),
			("Existing Customer", self.deal.name, customer),
		)
		upsell.hosting_mrr = 1000
		upsell.save(ignore_permissions=True)
		move(upsell, "Won")
		retention = after_sale.revenue_retention(customer)
		self.assertEqual((retention["starting_mrr"], retention["expansion_mrr"]), (5000, 1000))
		self.assertEqual(retention["nrr"], 120)

	def test_churn_takes_mrr_out_of_nrr(self):
		customer = frappe.db.get_value("CRM Deal", self.deal.name, "erpnext_customer")
		after_sale.mark_churned(self.deal.name, "Closed the business")
		retention = after_sale.revenue_retention(customer)
		self.assertEqual((retention["churned_mrr"], retention["nrr"]), (5000, 0))
