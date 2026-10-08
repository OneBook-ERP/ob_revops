import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

from ob_revops.marketing import lists


def tag():
	return frappe.generate_hash(length=6)


def mobile():
	return "97" + str(int(frappe.generate_hash(length=8), 16))[-8:].rjust(8, "0")


def make_lead(**values):
	return frappe.get_doc(
		{"doctype": "CRM Lead", "first_name": "Dup", "source": "Cold Call", **values}
	).insert(ignore_permissions=True)


class TestListImport(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_import_files_every_new_row_under_the_batch_campaign_as_list_import(self):
		t = tag()
		csv = f"First Name,Last Name,Email,Mobile,Company\nAnu,R,anu-{t}@example.com,{mobile()},Anu Metals\nBala,S,bala-{t}@example.com,,Bala Traders\n"
		result = lists.import_leads(csv, new_campaign=f"List {t}")
		self.assertEqual(result["created"], 2)
		leads = frappe.get_all(
			"CRM Lead", filters={"campaign": f"List {t}"}, fields=["source", "organization", "import_batch"]
		)
		self.assertEqual(len(leads), 2)
		self.assertEqual({lead.source for lead in leads}, {"List Import"})
		self.assertTrue(all(lead.import_batch == result["batch"] for lead in leads))
		self.assertEqual(frappe.db.get_value("UTM Campaign", f"List {t}", "channel"), "List Import")

	def test_import_skips_people_already_in_crm_by_mobile_or_email(self):
		t = tag()
		number = mobile()
		existing = make_lead(email=f"known-{t}@example.com", mobile_no=number)
		csv = (
			"Name,Email,Phone\n"
			f"Known Again,KNOWN-{t}@Example.com,\n"
			f"Same Phone,,+91 {number[:5]} {number[5:]}\n"
			f"New Person,new-{t}@example.com,\n"
		)
		result = lists.import_leads(csv, new_campaign=f"List {t}")
		self.assertEqual(result["created"], 1)
		self.assertEqual(len(result["duplicates"]), 2)
		self.assertTrue(all(existing.name in d["matches"] for d in result["duplicates"]))

	def test_import_catches_duplicates_inside_the_same_file(self):
		t = tag()
		csv = f"Name,Email\nOne,twice-{t}@example.com\nTwo,Twice-{t}@example.com\n"
		result = lists.import_leads(csv, new_campaign=f"List {t}")
		self.assertEqual(result["created"], 1)
		self.assertEqual(result["duplicates"][0]["reason"], "earlier in this file")

	def test_dry_run_reports_without_creating(self):
		t = tag()
		csv = f"Name,Email\nDry,dry-{t}@example.com\n"
		result = lists.import_leads(csv, new_campaign=f"List {t}", dry_run=1)
		self.assertEqual(result["created"], 1)
		self.assertFalse(frappe.db.exists("CRM Lead", {"email": f"dry-{t}@example.com"}))
		self.assertFalse(frappe.db.exists("UTM Campaign", f"List {t}"))

	def test_import_needs_a_campaign(self):
		with self.assertRaises(frappe.ValidationError):
			lists.import_leads("Name,Email\nX,x@example.com\n")

	def test_rows_without_a_name_or_contact_are_reported_not_imported(self):
		t = tag()
		result = lists.import_leads(f"Name,Email\n,nameless-{t}@example.com\nNo Contact,\n", new_campaign=f"List {t}")
		self.assertEqual(result["created"], 0)
		self.assertEqual(len(result["errors"]), 2)


class TestDuplicates(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_finder_groups_leads_sharing_a_mobile(self):
		number = mobile()
		a = make_lead(mobile_no=number)
		b = make_lead(mobile_no=f"+91-{number}")
		groups = lists.find_duplicates()
		group = next(g for g in groups if g["key"] == number)
		self.assertEqual({lead["name"] for lead in group["leads"]}, {a.name, b.name})

	def test_merge_keeps_the_primary_fills_its_gaps_and_moves_activity(self):
		t = tag()
		number = mobile()
		primary = make_lead(mobile_no=number)
		duplicate = make_lead(mobile_no=number, email=f"merge-{t}@example.com", organization="Merged Co")
		duplicate.add_comment("Comment", "note on the duplicate")
		lists.merge_leads(primary.name, [duplicate.name])
		self.assertFalse(frappe.db.exists("CRM Lead", duplicate.name))
		primary.reload()
		self.assertEqual(primary.email, f"merge-{t}@example.com")
		self.assertEqual(primary.organization, "Merged Co")
		self.assertTrue(
			frappe.db.exists("Comment", {"reference_doctype": "CRM Lead", "reference_name": primary.name, "content": "note on the duplicate"})
		)

	def test_merge_is_for_managers(self):
		number = mobile()
		primary = make_lead(mobile_no=number)
		duplicate = make_lead(mobile_no=number)
		user = f"lists-{tag()}@example.com"
		frappe.get_doc(doctype="User", email=user, first_name="Rep", send_welcome_email=0).insert(ignore_permissions=True).add_roles("Sales User")
		frappe.set_user(user)
		with self.assertRaises(frappe.PermissionError):
			lists.merge_leads(primary.name, [duplicate.name])


class TestBulkImportTagging(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_tagging_files_that_days_unattributed_admin_leads_under_a_batch_campaign(self):
		day = add_days(getdate(), -400)
		lead = make_lead(source="Unattributed")
		other = make_lead(source="Cold Call")
		for name in (lead.name, other.name):
			frappe.db.set_value("CRM Lead", name, "creation", f"{day} 10:00:00", update_modified=False)
		campaign = f"Tag test {tag()}"
		summary = lists.tag_bulk_imports(batches={str(day): campaign}, dry_run=0)
		self.assertEqual(summary[str(day)], 1)
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, ["source", "campaign"]), ("List Import", campaign))
		self.assertEqual(frappe.db.get_value("CRM Lead", other.name, "source"), "Cold Call")

	def test_tagging_refuses_sites_that_are_not_dev(self):
		original = frappe.local.site
		frappe.local.site = "atom.onebook.app"
		try:
			with self.assertRaises(frappe.ValidationError):
				lists.tag_bulk_imports(dry_run=1)
		finally:
			frappe.local.site = original
