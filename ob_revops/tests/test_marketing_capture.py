import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.marketing import capture, touch
from ob_revops.sales import partners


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
		self.assertEqual(touch.channel_for({"referrer": "", "landing_page": "https://onebook.app/"}), "Website - Direct")
		self.assertEqual(touch.channel_for({}), "Website - Unattributed")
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

	def test_the_endpoint_answers_the_same_for_a_known_person(self):
		frappe.local.request_ip = "test-ip"
		email = unique_email()
		first = capture.submit_lead(first_name="Ravi", email=email)
		again = capture.submit_lead(first_name="Ravi", email=email)
		self.assertEqual(first.keys(), again.keys())
		self.assertEqual(len(first["followup"]), len(again["followup"]))
		self.assertNotIn("lead", again)

	def test_a_partners_referral_code_credits_the_partner(self):
		frappe.set_user("Administrator")
		code = f"partner-{frappe.generate_hash(length=5)}"
		partner = partners.save_partner({"partner_name": f"Acme {code}"})
		frappe.db.set_value("Sales Partner", partner, "referral_code", code)
		frappe.set_user("Guest")
		known = self.submit(first_name="Ref", email=unique_email(), touch={"utm_source": code, "utm_medium": "referral", "landing_page": "https://onebook.app/"})
		unknown = self.submit(first_name="Ref", email=unique_email(), touch={"utm_source": "partner-nobody", "utm_medium": "referral", "landing_page": "https://onebook.app/"})
		self.assertEqual(frappe.db.get_value("CRM Lead", known["lead"], ["source", "referral_partner"]), ("Sales Partner", partner))
		self.assertEqual(frappe.db.get_value("CRM Lead", unknown["lead"], ["source", "referral_partner"]), ("Website - Unattributed", None))

	def test_a_follow_up_lands_on_the_lead_once(self):
		frappe.local.request_ip = "test-ip"
		email = unique_email()
		token = capture.submit_lead(first_name="Kavya", email=email)["followup"]
		lead = frappe.db.get_value("CRM Lead", {"email": email})
		self.assertEqual(capture.add_followup(token, message="Team 25, on Tally"), {"received": True})
		capture.add_followup(token, message="replayed")
		comments = frappe.get_all("Comment", filters={"reference_name": lead, "comment_type": "Comment"}, pluck="content")
		self.assertEqual(sum("Team 25, on Tally" in c for c in comments), 1)
		self.assertFalse(any("replayed" in c for c in comments))

	def test_website_answers_map_onto_crms_own_fields_only_where_they_fit(self):
		exact = self.submit(first_name="Divya", email=unique_email(), custom_company_size_meta="21-50", industry="Trading")
		straddling = self.submit(first_name="Gopal", email=unique_email(), custom_company_size_meta="5-20", industry="Other")
		self.assertEqual(frappe.db.get_value("CRM Lead", exact["lead"], ["no_of_employees", "industry"]), ("11-50", "Retail & Wholesale"))
		# "1-10" is Frappe's implicit first option, not a mapped answer.
		self.assertEqual(frappe.db.get_value("CRM Lead", straddling["lead"], ["no_of_employees", "industry"]), ("1-10", None))

	def test_a_follow_up_fills_the_fit_inputs_that_are_still_empty(self):
		frappe.local.request_ip = "test-ip"
		email = unique_email()
		token = capture.submit_lead(first_name="Lakshmi", email=email, industry="Education")["followup"]
		capture.add_followup(token, custom_company_size_meta="21-50", industry="Healthcare")
		lead = frappe.db.get_value("CRM Lead", {"email": email}, ["no_of_employees", "industry"])
		self.assertEqual(lead, ("11-50", "Education"))

	def test_a_bot_gets_a_token_that_matches_nothing(self):
		frappe.local.request_ip = "test-ip"
		answer = capture.submit_lead(first_name="Bot", email=unique_email(), nickname="x")
		self.assertTrue(answer["followup"])
		self.assertEqual(capture.add_followup(answer["followup"], message="spam"), {"received": True})

	def test_the_sites_own_lead_fields_are_kept_and_unknown_options_dropped(self):
		partner = self.submit(first_name="Meena", email=unique_email(), custom_lead_type="Partner")
		odd = self.submit(first_name="Arun", email=unique_email(), custom_lead_type="Vendor")
		self.assertEqual(frappe.db.get_value("CRM Lead", partner["lead"], "custom_lead_type"), "Partner")
		self.assertNotEqual(frappe.db.get_value("CRM Lead", odd["lead"], "custom_lead_type"), "Vendor")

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


class TestCrmFormLead(IntegrationTestCase):
	"""A lead from one of CRM's own forms, as CRM's form flow inserts it."""

	def setUp(self):
		from crm.api.form import ensure_form_source

		frappe.set_user("Administrator")
		ensure_form_source()  # CRM makes it when its forms are first used
		self.campaign = "Cap Expo Pune"
		if not frappe.db.exists("UTM Campaign", self.campaign):
			frappe.get_doc(
				{"doctype": "UTM Campaign", "__newname": self.campaign, "slug": "cap-expo-pune", "channel": "Exhibition / Event"}
			).insert()
		self.form = frappe.db.get_value("Web Form", {"title": "Cap Expo form"}) or frappe.get_doc(
			{
				"doctype": "Web Form",
				"title": "Cap Expo form",
				"route": "cap-expo-form",
				"doc_type": "CRM Lead",
				"revops_campaign": self.campaign,
				"revops_offer": "Demo Request",
				"web_form_fields": [{"fieldname": "first_name", "fieldtype": "Data", "label": "First Name"}],
			}
		).insert(ignore_permissions=True).name
		frappe.flags.in_web_form = True
		frappe.form_dict.web_form = self.form

	def tearDown(self):
		frappe.flags.in_web_form = False
		frappe.form_dict.pop("web_form", None)

	def submit(self, **values):
		return frappe.get_doc({"doctype": "CRM Lead", "first_name": "Vijay", "mobile_no": unique_mobile(), **values}).insert()

	def test_the_form_files_the_lead_under_its_event_campaign(self):
		lead = self.submit()
		self.assertEqual(lead.campaign, self.campaign)
		self.assertEqual(lead.source, "Exhibition / Event")
		self.assertEqual(lead.offer, "Demo Request")

	def test_staff_filling_the_form_at_the_stall_own_the_lead(self):
		self.assertEqual(self.submit().lead_owner, "Administrator")

	def test_notes_from_the_form_become_a_note_on_the_lead(self):
		lead = self.submit(capture_notes="Wants a demo next week")
		self.assertTrue(frappe.db.exists("FCRM Note", {"reference_docname": lead.name, "title": "Met at event"}))

	def test_a_known_person_is_flagged_not_refused(self):
		mobile = unique_mobile()
		first, second = self.submit(mobile_no=mobile), self.submit(mobile_no=mobile)
		self.assertNotEqual(first.name, second.name)
		self.assertTrue(frappe.db.exists("Comment", {"reference_name": first.name, "content": ["like", f"%{second.name}%"]}))

	def test_a_form_without_a_campaign_is_unattributed(self):
		frappe.db.set_value("Web Form", self.form, {"revops_campaign": None, "revops_offer": None})
		self.addCleanup(
			frappe.db.set_value, "Web Form", self.form, {"revops_campaign": self.campaign, "revops_offer": "Demo Request"}
		)
		lead = self.submit(source="Web Form")
		self.assertEqual(lead.source, "Unattributed")


class TestOneChatLead(IntegrationTestCase):
	def test_a_chat_lead_without_a_tracked_link_still_gets_the_whatsapp_offer(self):
		frappe.set_user("Administrator")
		lead = frappe.get_doc({"doctype": "CRM Lead", "first_name": "Anil", "mobile_no": unique_mobile(), "source": "WhatsApp"}).insert()
		self.assertEqual(lead.offer, "WhatsApp Chat")
		self.assertFalse(lead.campaign)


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
		self.assertEqual(lead.source, "Facebook")
		self.assertEqual(lead.campaign, campaign)
		self.assertEqual(lead.offer, "Process Audit")
