from urllib.parse import parse_qs, urlparse

import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.marketing import oauth
from ob_revops.marketing.http import PlatformError
from ob_revops.tests.marketing_fakes import connect, integration


class TestConnect(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_the_google_client_asks_for_every_google_platform_and_a_refresh_token(self):
		oauth.save_client("Google", "google-client", "google-secret")
		app = frappe.get_doc("Connected App", oauth.app_name("Google"))
		self.assertIn("https://www.googleapis.com/auth/adwords", app.get_scopes())
		self.assertIn("https://www.googleapis.com/auth/analytics.readonly", app.get_scopes())
		self.assertEqual(app.get_query_params(), {"access_type": "offline", "prompt": "consent"})
		self.assertEqual(app.redirect_uri, oauth.redirect_uri("Google"))
		self.assertTrue(app.redirect_uri.endswith(".callback/revops-google"), app.redirect_uri)

	def test_connect_sends_the_person_to_googles_consent_page(self):
		oauth.save_client("Google", "google-client", "google-secret")
		url = urlparse(oauth.start("Google"))
		query = parse_qs(url.query)
		self.assertEqual(url.netloc, "accounts.google.com")
		self.assertEqual(query["client_id"], ["google-client"])
		self.assertEqual(query["access_type"], ["offline"])
		self.assertIn("https://www.googleapis.com/auth/adwords", query["scope"][0])

	def test_connect_needs_the_client_first(self):
		name = oauth.app_name("LinkedIn Page")
		if name:
			frappe.db.set_value("Connected App", name, "client_id", None)
		with self.assertRaises(frappe.ValidationError):
			oauth.start("LinkedIn Page")

	def test_confirming_records_who_connected_on_every_platform_of_the_provider(self):
		for platform in oauth.PROVIDERS["Google"]["platforms"]:
			integration(platform)
		connect("Google Ads")
		frappe.db.set_value("RevOps Integration", "Google Ads", "connected_by", None)
		oauth.confirm("Google")
		for platform in oauth.PROVIDERS["Google"]["platforms"]:
			self.assertEqual(frappe.db.get_value("RevOps Integration", platform, "connected_by"), "Administrator")

	def test_syncs_use_the_connected_persons_token(self):
		doc = integration("LinkedIn Ads", connected_token="li-live")
		doc.reload()
		self.assertEqual(oauth.token(doc), "li-live")

	def test_a_platform_nobody_connected_says_how_to_fix_it(self):
		doc = integration("YouTube")
		with self.assertRaises(PlatformError) as raised:
			oauth.token(doc)
		self.assertIn("connect Google", str(raised.exception))

	def test_disconnect_forgets_the_token_and_the_person(self):
		integration("LinkedIn Page", connected_token="li-page")
		app = oauth.app_name("LinkedIn Page")
		oauth.disconnect("LinkedIn Page")
		self.assertFalse(frappe.db.get_value("RevOps Integration", "LinkedIn Page", "connected_by"))
		self.assertFalse(frappe.db.exists("Token Cache", f"{app}-Administrator"))

	def test_linkedin_shows_when_to_reconnect(self):
		integration("LinkedIn Ads", connected_token="li-live")
		self.assertTrue(oauth.status("LinkedIn Ads")["reconnect_by"])
		self.assertFalse(oauth.status("Google")["reconnect_by"])

	def test_only_marketing_managers_connect(self):
		email = f"oauth-rep-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Rep", "send_welcome_email": 0, "roles": [{"role": "Sales User"}]}
		).insert(ignore_permissions=True)
		frappe.set_user(email)
		try:
			with self.assertRaises(frappe.PermissionError):
				oauth.start("Google")
		finally:
			frappe.set_user("Administrator")
