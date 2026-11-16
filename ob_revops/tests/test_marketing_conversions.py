import hashlib
import os
import time
from contextlib import contextmanager
from zoneinfo import ZoneInfo

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_system_timezone

from ob_revops.marketing import conversions
from ob_revops.tests.marketing_fakes import FakePlatform, integration

GOOGLE = {"connected_token": "ya29.test-token", "developer_token": "d", "account_id": "1234567890"}


def sha(text):
	return hashlib.sha256(text.encode()).hexdigest()


def unique():
	return frappe.generate_hash(length=6)


class ConversionCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.delete("RevOps Conversion Event")
		for platform in ("Google Ads", "Meta Ads", "LinkedIn Ads"):
			if frappe.db.exists("RevOps Integration", platform):
				frappe.delete_doc("RevOps Integration", platform, force=True)

	def lead(self, **values):
		return frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Conv",
				"email": f"Conv-{unique()}@Example.com",
				"mobile_no": "98765 43210",
				"source": "Google Ads",
				"offer": "Demo Request",
				"icp_fit": "A - Ideal",
				**values,
			}
		).insert()

	def qualify(self, lead):
		lead.status = "Qualified"
		lead.save()


class TestGoogleOfflineConversions(ConversionCase):
	def test_qualifying_a_consenting_lead_uploads_its_gclid_and_hashed_email(self):
		integration("Google Ads", conversion_actions="Qualified = 555\nWon = customers/1234567890/conversionActions/556", **GOOGLE)
		lead = self.lead(gclid="G-CONV", marketing_consent=1)
		fake = FakePlatform([("POST", "oauth2", "google_token.json"), ("POST", ":uploadClickConversions", "google_upload_click_conversions.json")])
		with fake.patch():
			self.qualify(lead)
		body = fake.called(":uploadClickConversions")[0]["json"]["conversions"][0]
		self.assertEqual(body["gclid"], "G-CONV")
		self.assertEqual(body["conversionAction"], "customers/1234567890/conversionActions/555")
		self.assertIn({"hashedEmail": sha(lead.email.strip().lower())}, body["userIdentifiers"])
		self.assertIn({"hashedPhoneNumber": sha("+919876543210")}, body["userIdentifiers"])
		event = frappe.get_all("RevOps Conversion Event", filters={"reference_name": lead.name}, fields=["status", "event", "platform"])
		self.assertEqual([(e.status, e.event, e.platform) for e in event], [("Sent", "Qualified", "Google Ads")])

	def test_without_consent_nothing_is_sent_or_queued(self):
		integration("Google Ads", conversion_actions="Qualified=555", **GOOGLE)
		lead = self.lead(gclid="G-NO", marketing_consent=0)
		fake = FakePlatform([])
		with fake.patch():
			self.qualify(lead)
		self.assertEqual(fake.calls, [])
		self.assertFalse(frappe.db.exists("RevOps Conversion Event", {"reference_name": lead.name}))

	def test_an_event_with_no_mapped_conversion_action_is_not_sent(self):
		integration("Google Ads", conversion_actions="Won=556", **GOOGLE)
		lead = self.lead(gclid="G-X", marketing_consent=1)
		with FakePlatform([]).patch():
			self.qualify(lead)
		self.assertFalse(frappe.db.exists("RevOps Conversion Event", {"reference_name": lead.name}))

	def test_a_rejected_upload_is_marked_failed_with_googles_reason(self):
		integration("Google Ads", conversion_actions="Qualified=555", **GOOGLE)
		lead = self.lead(gclid="G-OLD", marketing_consent=1)
		with FakePlatform([("POST", "oauth2", "google_token.json"), ("POST", ":uploadClickConversions", "google_upload_partial_failure.json")]).patch():
			self.qualify(lead)
		status, error = frappe.db.get_value("RevOps Conversion Event", {"reference_name": lead.name}, ["status", "error"])
		self.assertEqual(status, "Failed")
		self.assertIn("too old", error)

	def test_the_same_event_is_sent_once(self):
		integration("Google Ads", conversion_actions="Qualified=555", **GOOGLE)
		lead = self.lead(gclid="G-ONCE", marketing_consent=1)
		fake = FakePlatform([("POST", "oauth2", "google_token.json"), ("POST", ":uploadClickConversions", "google_upload_click_conversions.json")])
		with fake.patch():
			self.qualify(lead)
			lead.status = "Nurture"
			lead.save()
			self.qualify(lead)
		self.assertEqual(len(fake.called(":uploadClickConversions")), 1)


class TestMetaAndLinkedIn(ConversionCase):
	def test_won_deal_goes_to_meta_capi_with_the_meta_lead_id_and_value(self):
		integration("Meta Ads", property_id="dataset-1", access_token="tok", conversion_actions="Won=Purchase")
		# Unique per run: facebook_lead_id is a unique column and test data stays between runs.
		meta_lead_id = int("9" + str(int(frappe.generate_hash(length=10), 16))[-12:])
		lead = self.lead(marketing_consent=1, facebook_lead_id=str(meta_lead_id), source="Meta Ads", offer="Process Audit")
		organization = f"Conv Org {unique()}"
		frappe.get_doc({"doctype": "CRM Organization", "organization_name": organization}).insert()
		deal = frappe.get_doc(
			{"doctype": "CRM Deal", "lead": lead.name, "organization": organization, "source": "Meta Ads", "marketing_consent": 1, "implementation_fee": 300000, "hosting_mrr": 10000}
		).insert()
		fake = FakePlatform([("POST", "dataset-1/events", "meta_capi_events.json")])
		with fake.patch():
			deal.status = "Won"
			deal.save()
		data = fake.calls[0]["json"]["data"][0]
		self.assertEqual(data["event_name"], "Purchase")
		self.assertEqual(data["action_source"], "system_generated")
		self.assertEqual(data["user_data"]["lead_id"], meta_lead_id)
		self.assertEqual(data["custom_data"]["value"], 420000)
		self.assertEqual(data["custom_data"]["event_source"], "crm")

	def test_linkedin_conversion_carries_the_click_id_and_hashed_email(self):
		integration("LinkedIn Ads", connected_token="tok", conversion_actions="Qualified=987")
		lead = self.lead(marketing_consent=1, li_fat_id="li-uuid-1", source="LinkedIn Ads", offer="Process Audit")
		fake = FakePlatform([("POST", "/rest/conversionEvents", lambda url, params, body: {})])
		with fake.patch():
			self.qualify(lead)
		body = fake.calls[0]["json"]
		self.assertEqual(body["conversion"], "urn:lla:llaPartnerConversion:987")
		self.assertIn({"idType": "LINKEDIN_FIRST_PARTY_ADS_TRACKING_UUID", "idValue": "li-uuid-1"}, body["user"]["userIds"])
		self.assertIn({"idType": "SHA256_EMAIL", "idValue": sha(lead.email.strip().lower())}, body["user"]["userIds"])

	def test_a_lead_with_nothing_a_platform_can_match_on_is_skipped(self):
		integration("LinkedIn Ads", connected_token="tok", conversion_actions="Qualified=987")
		lead = self.lead(marketing_consent=1, email=None, mobile_no="9876501234")
		with FakePlatform([]).patch():
			self.qualify(lead)
		self.assertFalse(frappe.db.exists("RevOps Conversion Event", {"reference_name": lead.name, "platform": "LinkedIn Ads"}))


class TestQualitySignals(ConversionCase):
	def test_an_mql_goes_to_meta_with_its_browser_ids(self):
		integration("Meta Ads", property_id="dataset-1", access_token="tok", conversion_actions="MQL=QualifiedLead")
		fake = FakePlatform([("POST", "dataset-1/events", "meta_capi_events.json")])
		with fake.patch():
			lead = self.lead(marketing_consent=1, lead_temperature="Hot", fbclid="IwAR-click", fbp="fb.1.1700000000000.123", source="Meta Ads")
		self.assertTrue(lead.mql)
		user_data = fake.calls[0]["json"]["data"][0]["user_data"]
		self.assertEqual(user_data["fbp"], "fb.1.1700000000000.123")
		self.assertRegex(user_data["fbc"], r"^fb\.1\.\d{13}\.IwAR-click$")

	def test_test_mode_uses_metas_test_events_and_is_marked_tested(self):
		integration("Meta Ads", property_id="dataset-1", access_token="tok", conversion_actions="Qualified=QualifiedLead", test_mode=1, test_event_code="TEST123")
		lead = self.lead(marketing_consent=1, source="Meta Ads")
		fake = FakePlatform([("POST", "dataset-1/events", "meta_capi_events.json")])
		with fake.patch():
			self.qualify(lead)
		self.assertEqual(fake.calls[0]["json"]["test_event_code"], "TEST123")
		self.assertEqual(frappe.db.get_value("RevOps Conversion Event", {"reference_name": lead.name}, "status"), "Tested")

	def test_test_mode_on_google_only_validates(self):
		integration("Google Ads", conversion_actions="Qualified=555", test_mode=1, **GOOGLE)
		lead = self.lead(gclid="G-TEST", marketing_consent=1)
		fake = FakePlatform([("POST", "oauth2", "google_token.json"), ("POST", ":uploadClickConversions", "google_upload_click_conversions.json")])
		with fake.patch():
			self.qualify(lead)
		self.assertIs(fake.called(":uploadClickConversions")[0]["json"]["validateOnly"], True)
		self.assertEqual(frappe.db.get_value("RevOps Conversion Event", {"reference_name": lead.name}, "status"), "Tested")

	def test_consent_withdrawn_before_sending_stops_the_send(self):
		integration("Google Ads", conversion_actions="Qualified=555", **GOOGLE)
		lead = self.lead(gclid="G-LATE", marketing_consent=1)
		event = frappe.get_doc(
			{"doctype": "RevOps Conversion Event", "reference_doctype": "CRM Lead", "reference_name": lead.name, "platform": "Google Ads", "event": "Qualified", "status": "Queued"}
		).insert()
		frappe.db.set_value("CRM Lead", lead.name, "marketing_consent", 0)
		fake = FakePlatform([])
		with fake.patch():
			conversions.send(event.name)
		self.assertEqual(fake.calls, [])
		self.assertEqual(frappe.db.get_value("RevOps Conversion Event", event.name, "status"), "Skipped")


class TestMetaCrmIntegration(ConversionCase):
	def test_event_time_is_unix_time_even_on_a_utc_server(self):
		integration("Meta Ads", property_id="dataset-1", access_token="tok", conversion_actions="Qualified=Qualified")
		lead = self.lead(marketing_consent=1, source="Meta Ads")
		fake = FakePlatform([("POST", "dataset-1/events", "meta_capi_events.json")])
		with utc_server(), fake.patch():
			self.qualify(lead)
		happened_at = frappe.db.get_value("RevOps Conversion Event", {"reference_name": lead.name}, "happened_at")
		expected = happened_at.replace(tzinfo=ZoneInfo(get_system_timezone())).timestamp()
		self.assertEqual(fake.calls[0]["json"]["data"][0]["event_time"], int(expected))

	def test_a_new_lead_sends_the_raw_lead_stage(self):
		integration("Meta Ads", property_id="dataset-1", access_token="tok", conversion_actions="New=Lead")
		fake = FakePlatform([("POST", "dataset-1/events", "meta_capi_events.json")])
		with fake.patch():
			self.lead(marketing_consent=1, source="Meta Ads")
		self.assertEqual(fake.calls[0]["json"]["data"][0]["event_name"], "Lead")

	def test_consent_ticked_only_on_the_deal_still_sends_its_events(self):
		integration("Meta Ads", property_id="dataset-1", access_token="tok", conversion_actions="Won=Purchase")
		lead = self.lead(marketing_consent=0, source="Meta Ads", offer="Process Audit")
		organization = f"Conv Org {unique()}"
		frappe.get_doc({"doctype": "CRM Organization", "organization_name": organization}).insert()
		deal = frappe.get_doc(
			{"doctype": "CRM Deal", "lead": lead.name, "organization": organization, "source": "Meta Ads", "marketing_consent": 1}
		).insert()
		fake = FakePlatform([("POST", "dataset-1/events", "meta_capi_events.json")])
		with fake.patch():
			deal.status = "Won"
			deal.save()
		self.assertEqual(len(fake.calls), 1)
		event = frappe.db.get_value("RevOps Conversion Event", {"reference_name": lead.name, "event": "Won"}, ["status", "response"], as_dict=True)
		self.assertEqual(event.status, "Sent")
		self.assertIn("fbtrace_id", event.response)


@contextmanager
def utc_server():
	previous = os.environ.get("TZ")
	os.environ["TZ"] = "UTC"
	time.tzset()
	try:
		yield
	finally:
		if previous is None:
			os.environ.pop("TZ")
		else:
			os.environ["TZ"] = previous
		time.tzset()
