import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.setup import ensure_custom_fields


class TestCustomFields(IntegrationTestCase):
	def test_a_custom_field_frappe_made_standard_no_longer_blocks_ours(self):
		# A site whose CRM predates Frappe's own Email Template.reference_doctype
		# carries both; written raw, as validation would refuse it today.
		frappe.get_doc(
			doctype="Custom Field",
			name="Email Template-reference_doctype",
			dt="Email Template",
			fieldname="reference_doctype",
			fieldtype="Link",
			options="DocType",
			label="Doctype",
		).db_insert()
		frappe.clear_cache(doctype="Email Template")

		ensure_custom_fields()

		self.assertFalse(frappe.db.exists("Custom Field", "Email Template-reference_doctype"))
		meta = frappe.get_meta("Email Template")
		self.assertEqual([field.fieldname for field in meta.fields].count("reference_doctype"), 1)
		self.assertTrue(meta.has_field("offer"))
