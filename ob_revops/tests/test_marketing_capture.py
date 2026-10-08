import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.marketing import capture, touch


def unique_email():
	return f"cap-{frappe.generate_hash(length=8)}@example.com"


def unique_mobile():
	return "98" + str(int(frappe.generate_hash(length=8), 16))[-8:].rjust(8, "0")


class TestTouchRules(IntegrationTestCase):
	def test_gclid_means_google_ads_even_without_utm(self):
		self.assertEqual(touch.channel_for({"gclid": "abc"}), "Google Ads")

	def test_paid_medium_on_social_sources_means_the_paid_channel(self):
		self.assertEqual(touch.channel_for({"utm_source": "facebook", "utm_medium": "cpc"}), "Meta Ads")
		self.assertEqual(touch.channel_for({"utm_source": "linkedin", "utm_medium": "paid"}), "LinkedIn Ads")
		self.assertEqual(touch.channel_for({"utm_source": "youtube", "utm_medium": "video_ads"}), "YouTube Ads")

	def test_unpaid_social_sources_are_organic_channels(self):
		self.assertEqual(touch.channel_for({"utm_source": "linkedin", "utm_medium": "social"}), "LinkedIn Organic")
		self.assertEqual(touch.channel_for({"utm_source": "ig"}), "Instagram")
		self.assertEqual(touch.channel_for({"utm_source": "youtube"}), "YouTube")

	def test_without_utm_the_referrer_decides(self):
		self.assertEqual(touch.channel_for({"referrer": "https://www.google.com/"}), "Website - Search")
		self.assertEqual(touch.channel_for({"referrer": ""}), "Website - Direct")
		self.assertEqual(touch.channel_for({"referrer": "https://someblog.example/post"}), "Website - Unattributed")

	def test_fbclid_alone_is_not_taken_as_paid(self):
		# Meta adds fbclid to organic shares too; calling it Meta Ads would inflate paid.
		self.assertEqual(touch.channel_for({"fbclid": "x", "referrer": "https://l.facebook.com/"}), "Website - Unattributed")

	def test_mobile_keeps_last_ten_digits(self):
		self.assertEqual(touch.normalise_mobile("+91 98765-43210"), "9876543210")
		self.assertEqual(touch.normalise_mobile("098765 43210"), "9876543210")
		self.assertEqual(touch.normalise_mobile(""), "")

	def test_email_is_lower_cased_and_trimmed(self):
		self.assertEqual(touch.normalise_email("  Ravi@Example.COM "), "ravi@example.com")


class TestWebsiteCapture(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Guest")
		capture.reset_rate_limit("test-ip")

	def tearDown(self):
		frappe.set_user("Administrator")

	def campaign(self, slug, offer=None):
		frappe.set_user("Administrator")
		name = f"Cap {slug}"
		if not frappe.db.exists("UTM Campaign", name):
			frappe.get_doc(
				{"doctype": "UTM Campaign", "name": name, "__newname": name, "slug": slug, "offer": offer}
			).insert(ignore_permissions=True)
		frappe.set_user("Guest")
		return name

	def submit(self, **values):
		return capture.create_from_form(dict(values), ip="test-ip")

	def test_form_lead_gets_channel_offer_campaign_and_both_touches(self):
		campaign = self.campaign("cap-audit-q4")
		email = unique_email()
		result = self.submit(
			first_name="Asha",
			email=email,
			offer="Process Audit",
			consent=1,
			consent_text="You may contact me.",
			touch={"utm_source": "google", "utm_medium": "cpc", "utm_campaign": "cap-audit-q4", "gclid": "G1", "landing_page": "https://onebook.app/audit"},
			first_touch={"utm_source": "youtube", "utm_campaign": "unknown-video", "landing_page": "https://onebook.app/", "at": "2026-09-01T10:00:00Z"},
		)
		lead = frappe.get_doc("CRM Lead", result["lead"])
		# Channel comes from the first touch; the converting click stays in utm_*.
		self.assertEqual(lead.source, "YouTube")
		self.assertEqual(lead.first_touch_source, "youtube")
		self.assertEqual(lead.utm_source, "google")
		self.assertEqual(lead.gclid, "G1")
		self.assertEqual(lead.campaign, campaign)
		self.assertEqual(lead.offer, "Process Audit")
		self.assertEqual(lead.email, email)
		self.assertTrue(lead.marketing_consent)
		self.assertEqual(lead.consent_text, "You may contact me.")
		self.assertTrue(lead.consent_on)

	def test_form_without_offer_files_as_contact_form(self):
		result = self.submit(first_name="Ravi", mobile_no=unique_mobile())
		self.assertEqual(frappe.db.get_value("CRM Lead", result["lead"], "offer"), "Contact Form")

	def test_campaign_offer_fills_when_the_form_sends_none(self):
		campaign = self.campaign("cap-trial", offer="Free Trial")
		result = self.submit(first_name="Meena", email=unique_email(), touch={"utm_campaign": "cap-trial", "utm_source": "newsletter"})
		lead = frappe.db.get_value("CRM Lead", result["lead"], ["campaign", "offer"], as_dict=True)
		self.assertEqual(lead.campaign, campaign)
		self.assertEqual(lead.offer, "Free Trial")

	def test_a_returning_person_is_not_a_new_lead(self):
		mobile = unique_mobile()
		first = self.submit(first_name="Kiran", mobile_no=f"+91 {mobile}")
		second = self.submit(first_name="Kiran", mobile_no=f"0{mobile}", offer="Demo Request")
		self.assertEqual(first["lead"], second["lead"])
		self.assertTrue(second["existing"])
		frappe.set_user("Administrator")
		comments = frappe.get_all(
			"Comment", filters={"reference_doctype": "CRM Lead", "reference_name": first["lead"]}, pluck="content"
		)
		self.assertTrue(any("Demo Request" in c for c in comments))

	def test_form_needs_a_name_and_a_way_to_reach_them(self):
		with self.assertRaises(frappe.ValidationError):
			self.submit(first_name="", email=unique_email())
		with self.assertRaises(frappe.ValidationError):
			self.submit(first_name="Nobody")
		with self.assertRaises(frappe.ValidationError):
			self.submit(first_name="Bad", email="not-an-email")

	def test_unknown_offer_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.submit(first_name="Odd", email=unique_email(), offer="Free Lunch")

	def test_honeypot_filled_means_a_bot_and_no_lead(self):
		before = frappe.db.count("CRM Lead")
		result = self.submit(first_name="Bot", email=unique_email(), nickname="http://spam")
		self.assertIsNone(result["lead"])
		self.assertEqual(frappe.db.count("CRM Lead"), before)

	def test_too_many_submissions_from_one_address_are_refused(self):
		for _ in range(capture.RATE_LIMIT):
			self.submit(first_name="Same", email=unique_email())
		with self.assertRaises(frappe.RateLimitExceededError):
			self.submit(first_name="Same", email=unique_email())


class TestWhatsAppCapture(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Guest")
		capture.reset_rate_limit("wa-ip")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_click_then_message_makes_a_whatsapp_lead_with_the_click_touch(self):
		click = capture.record_whatsapp_click(
			{"touch": {"utm_source": "google", "utm_medium": "cpc", "gclid": "WG1"}, "page": "https://onebook.app/pricing"},
			ip="wa-ip",
		)
		self.assertIn("wa.me", click["url"])
		self.assertIn(click["ref"], click["url"])
		frappe.set_user("Administrator")
		mobile = unique_mobile()
		lead = capture.lead_from_whatsapp(f"91{mobile}", f"Hi, I'd like to know more. Ref: {click['ref']}", "Suresh")
		doc = frappe.get_doc("CRM Lead", lead)
		self.assertEqual(doc.source, "WhatsApp")
		self.assertEqual(doc.offer, "WhatsApp Chat")
		self.assertEqual(doc.gclid, "WG1")
		self.assertEqual(doc.landing_page, "https://onebook.app/pricing")
		self.assertEqual(frappe.db.get_value("WhatsApp Click", click["ref"], "lead"), lead)

	def test_message_from_a_known_number_does_not_make_another_lead(self):
		frappe.set_user("Administrator")
		mobile = unique_mobile()
		first = capture.lead_from_whatsapp(f"91{mobile}", "hello", "Anil")
		second = capture.lead_from_whatsapp(f"+91 {mobile}", "hello again", "Anil")
		self.assertEqual(first, second)


class TestEventCapture(IntegrationTestCase):
	def test_event_capture_files_lead_under_the_event_campaign(self):
		frappe.set_user("Administrator")
		name = "Cap Expo Pune"
		if not frappe.db.exists("UTM Campaign", name):
			frappe.get_doc({"doctype": "UTM Campaign", "__newname": name, "slug": "cap-expo-pune"}).insert()
		result = capture.event_capture(first_name="Vijay", mobile_no=unique_mobile(), campaign=name, notes="Wants a demo next week")
		lead = frappe.get_doc("CRM Lead", result["lead"])
		self.assertEqual(lead.source, "Exhibition / Event")
		self.assertEqual(lead.campaign, name)
		self.assertEqual(lead.lead_owner, "Administrator")


class TestMetaLeadForm(IntegrationTestCase):
	def test_facebook_form_campaign_and_offer_reach_the_synced_lead(self):
		frappe.set_user("Administrator")
		campaign = "Cap Meta Form"
		if not frappe.db.exists("UTM Campaign", campaign):
			frappe.get_doc({"doctype": "UTM Campaign", "__newname": campaign}).insert()
		if not frappe.db.exists("Facebook Page", "cap-page"):
			frappe.get_doc({"doctype": "Facebook Page", "id": "cap-page", "page_name": "Cap Page", "account_id": "1"}).insert(ignore_permissions=True)
		form_id = f"cap-form-{frappe.generate_hash(length=5)}"
		frappe.get_doc(
			{"doctype": "Facebook Lead Form", "id": form_id, "page": "cap-page", "form_name": "Audit form", "campaign": campaign, "offer": "Process Audit"}
		).insert(ignore_permissions=True)
		lead = frappe.get_doc(
			{"doctype": "CRM Lead", "first_name": "Fb", "source": "Facebook", "facebook_form_id": form_id, "email": unique_email()}
		).insert(ignore_permissions=True)
		self.assertEqual(lead.source, "Meta Ads")
		self.assertEqual(lead.campaign, campaign)
		self.assertEqual(lead.offer, "Process Audit")
