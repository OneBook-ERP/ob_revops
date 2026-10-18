import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.foundations import cleanup
from ob_revops.foundations.cleanup import website_notes
from ob_revops.tests.sales_fixtures import make_lead

TALLY_NOTE = (
	"Switch-from-Tally page. Form: Free consultation. Currently using: zoho (CTA: hero)<br>"
	"Page: https://onebook.app/tally?gad_source=5&amp;gad_campaignid=243&amp;gclid=G-NOTE<br>"
	"Traffic: paid_google | source=searchesfeed.com | medium= | campaign= | landing=/tally | gclid=G-NOTE"
)
WIZARD_NOTE = "Self Diagnosis Wizard results:\nIndustry: Education\nTeam size: 21-50\nAnnual turnover: 1cr-25cr\nCurrent tool: Tally"


def note(lead, content):
	frappe.get_doc(
		{"doctype": "Comment", "comment_type": "Comment", "reference_doctype": "CRM Lead", "reference_name": lead.name, "content": content}
	).insert(ignore_permissions=True)


class TestWebsiteNotes(IntegrationTestCase):
	def test_a_tally_page_note_becomes_fields(self):
		found = website_notes.parse(website_notes.comment_text(TALLY_NOTE))
		self.assertEqual(found["gclid"], "G-NOTE")
		self.assertEqual(found["landing_page"], "https://onebook.app/tally")
		self.assertEqual(found["referrer"], "https://searchesfeed.com/")
		self.assertEqual((found["offer"], found["custom_current_system"], found["custom_cta"]), ("Demo Request", "Zoho", "hero"))
		self.assertNotIn("utm_source", found)

	def test_wizard_answers_map_only_where_they_fit(self):
		found = website_notes.parse(WIZARD_NOTE)
		self.assertEqual((found["industry"], found["no_of_employees"], found["custom_company_size_meta"]), ("Education", "11-50", "21-50"))
		self.assertNotIn("annual_revenue", found)

	def test_a_note_files_an_unattributed_lead_under_its_channel_and_keeps_set_fields(self):
		lead = make_lead(source="Website - Unattributed", custom_cta="footer")
		note(lead, TALLY_NOTE)
		fills = website_notes.lead_fills(frappe.get_doc("CRM Lead", lead.name), [TALLY_NOTE])
		self.assertEqual(fills["source"], "Google Ads")
		self.assertEqual(fills["lead_temperature"], "Hot")
		self.assertNotIn("custom_cta", fills)

	def test_no_referrer_without_a_traffic_line_is_not_called_direct(self):
		lead = make_lead(source="Website - Unattributed")
		page_only = "Page: https://onebook.app/contact"
		fills = website_notes.lead_fills(frappe.get_doc("CRM Lead", lead.name), [page_only])
		self.assertNotIn("source", fills)
		self.assertIsNone(fills.get("first_touch_source"))
		self.assertEqual(fills["landing_page"], "https://onebook.app/contact")


class TestCleanupRun(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_a_dry_run_changes_nothing_and_an_apply_fills_and_notes_the_lead(self):
		lead = make_lead(source="Website - Unattributed", email=f"Clean-{frappe.generate_hash(length=6)}@Example.com ")
		note(lead, TALLY_NOTE)
		dry = cleanup.run()
		self.assertFalse(dry["applied"])
		self.assertFalse(frappe.db.get_value("CRM Lead", lead.name, "gclid"))
		cleanup.run(apply_on=frappe.local.site)
		values = frappe.db.get_value("CRM Lead", lead.name, ["gclid", "source", "email"], as_dict=True)
		self.assertEqual((values.gclid, values.source), ("G-NOTE", "Google Ads"))
		self.assertEqual(values.email, values.email.strip().lower())
		self.assertTrue(frappe.db.exists("Comment", {"reference_name": lead.name, "comment_type": "Info", "content": ["like", "RevOps data cleanup%"]}))

	def test_running_again_changes_nothing_more(self):
		lead = make_lead(source="Website - Unattributed")
		note(lead, TALLY_NOTE)
		cleanup.run(apply_on=frappe.local.site)
		self.assertNotIn(lead.name, [name for _doctype, name, _fields in cleanup.plan()])
