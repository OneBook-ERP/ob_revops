import frappe
from frappe.tests import IntegrationTestCase

from crm.fcrm.doctype.crm_fields_layout.crm_fields_layout import get_sidepanel_sections

from ob_revops.foundations import permissions
from ob_revops.foundations.setup import run as setup_foundations


def make_user(*roles):
	email = f"fnd-{frappe.generate_hash(length=8)}@example.com"
	user = frappe.get_doc(doctype="User", email=email, first_name="Perm Tester", send_welcome_email=0).insert(
		ignore_permissions=True
	)
	user.add_roles(*roles)
	return email


class FoundationsCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_foundations()

	def tearDown(self):
		frappe.set_user("Administrator")


class TestRoles(FoundationsCase):
	def test_marketing_roles_exist_with_desk_access(self):
		for role in ("Marketing User", "Marketing Manager"):
			self.assertEqual(frappe.db.get_value("Role", role, "desk_access"), 1)

	def test_setup_can_run_twice(self):
		setup_foundations()
		self.assertEqual(
			frappe.db.count("Custom DocPerm", {"parent": "Lead Offer", "role": "Marketing User", "permlevel": 0}), 1
		)

	def test_marketing_user_edits_lead_offers_and_sales_only_reads_them(self):
		marketer, seller = make_user("Marketing User"), make_user("Sales User")
		self.assertTrue(frappe.has_permission("Lead Offer", "write", user=marketer))
		self.assertFalse(frappe.has_permission("Lead Offer", "delete", user=marketer))
		self.assertTrue(frappe.has_permission("Lead Offer", "read", user=seller))
		self.assertFalse(frappe.has_permission("Lead Offer", "write", user=seller))

	def test_marketing_manager_has_full_access_to_lead_offers(self):
		manager = make_user("Marketing Manager")
		for ptype in ("read", "write", "create", "delete"):
			self.assertTrue(frappe.has_permission("Lead Offer", ptype, user=manager), ptype)

	def test_existing_roles_keep_their_access_once_custom_perms_take_over(self):
		# Frappe ignores a doctype's own DocPerms once any Custom DocPerm exists.
		self.assertTrue(frappe.has_permission("Lead Offer", "delete", user=make_user("Sales Manager")))

	def test_marketing_users_work_on_campaigns_and_sales_reads_them(self):
		marketer, seller = make_user("Marketing User"), make_user("Sales User")
		self.assertTrue(frappe.has_permission("UTM Campaign", "write", user=marketer))
		self.assertTrue(frappe.has_permission("UTM Campaign", "read", user=seller))
		self.assertFalse(frappe.has_permission("UTM Campaign", "write", user=seller))

	def test_a_doctype_that_does_not_exist_yet_is_skipped(self):
		self.assertFalse(permissions.grant("RevOps Doctype Not Built Yet", permissions.MARKETING_ACCESS))

	def test_marketing_doctypes_that_exist_get_the_marketing_rules(self):
		built = [doctype for doctype in permissions.MARKETING_DOCTYPES if frappe.db.exists("DocType", doctype)]
		marketer = make_user("Marketing User")
		for doctype in built:
			self.assertTrue(frappe.has_permission(doctype, "read", user=marketer), doctype)


class TestMoneyVisibility(FoundationsCase):
	def deal(self, owner):
		deal = frappe.get_doc(
			{"doctype": "CRM Deal", "deal_owner": owner, "source": "Cold Call", "implementation_fee": 250000}
		).insert(ignore_permissions=True)
		return deal.name

	def test_deal_money_fields_sit_on_permlevel_one(self):
		meta = frappe.get_meta("CRM Deal")
		for fieldname in ("implementation_fee", "hosting_mrr", "support_amc"):
			self.assertEqual(meta.get_field(fieldname).permlevel, 1, fieldname)

	def test_a_sales_user_does_not_receive_deal_money(self):
		seller = make_user("Sales User")
		name = self.deal(seller)
		frappe.set_user(seller)
		# Frappe blanks a field the user cannot read to its empty value.
		self.assertFalse(frappe.client.get("CRM Deal", name).get("implementation_fee"))

	def test_a_sales_manager_receives_deal_money(self):
		manager = make_user("Sales Manager")
		name = self.deal(manager)
		frappe.set_user(manager)
		self.assertEqual(frappe.client.get("CRM Deal", name).get("implementation_fee"), 250000)

	def test_crm_side_panel_hides_money_from_sales_users_only(self):
		frappe.set_user(make_user("Sales User"))
		self.assertEqual(self.side_panel_field("implementation_fee").get("hidden"), 1)
		frappe.set_user(make_user("Sales Manager"))
		self.assertFalse(self.side_panel_field("implementation_fee").get("hidden"))

	def test_crm_list_asking_for_money_columns_drops_them_instead_of_failing(self):
		seller = make_user("Sales User")
		self.deal(seller)
		frappe.set_user(seller)
		rows = frappe.get_list("CRM Deal", fields=["name", "implementation_fee"], limit=1)
		self.assertTrue(rows)
		self.assertNotIn("implementation_fee", rows[0])

	def test_a_sales_user_saving_a_deal_keeps_its_money(self):
		seller = make_user("Sales User")
		name = self.deal(seller)
		frappe.set_user(seller)
		deal = frappe.get_doc("CRM Deal", name)
		deal.next_step = "Send proposal"
		deal.save()
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("CRM Deal", name, "implementation_fee"), 250000)

	def test_campaign_budget_is_for_managers(self):
		meta = frappe.get_meta("UTM Campaign")
		self.assertEqual(meta.get_field("budget").permlevel, 1)
		self.assertIn(1, meta.get_permlevel_access("read", user=make_user("Marketing Manager")))
		self.assertIn(1, meta.get_permlevel_access("read", user=make_user("Sales Manager")))
		self.assertNotIn(1, meta.get_permlevel_access("read", user=make_user("Marketing User")))
		self.assertNotIn(1, meta.get_permlevel_access("read", user=make_user("Sales User")))

	def test_a_money_field_that_does_not_exist_yet_is_skipped(self):
		self.assertFalse(permissions.hide_money("UTM Campaign", "revops_field_not_built_yet"))

	def side_panel_field(self, fieldname):
		for section in get_sidepanel_sections("CRM Deal"):
			for column in section.get("columns") or []:
				for field in column.get("fields") or []:
					if isinstance(field, dict) and field.get("fieldname") == fieldname:
						return field
		self.fail(f"{fieldname} is not on the CRM Deal side panel")


class TestMyDayIndex(FoundationsCase):
	def test_time_entries_are_indexed_by_user(self):
		self.assertTrue(frappe.db.get_column_index("tabOB Time Entry", "user"))
