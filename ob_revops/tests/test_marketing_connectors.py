"""Connectors against recorded platform responses. No test here reaches a platform."""

from unittest.mock import patch
from urllib.parse import unquote

import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.marketing import sync
from ob_revops.marketing.connectors import apollo, google
from ob_revops.tests.marketing_fakes import FakePlatform, ensure_rate, fixture, integration

GOOGLE_OAUTH = {"connected_token": "ya29.test-token"}


def unique():
	return frappe.generate_hash(length=6)


class ConnectorCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Ad Spend Daily")
		frappe.db.delete("Organic Metric Daily")
		frappe.db.delete("RevOps Sync Log")


class TestGoogleAds(ConnectorCase):
	def test_spend_sync_writes_a_row_per_ad_group_day_with_micros_converted(self):
		integration("Google Ads", account_id="123-456-7890", login_customer_id="111-222-3333", developer_token="dev", **GOOGLE_OAUTH)
		fake = FakePlatform([("POST", "oauth2.googleapis.com/token", "google_token.json"), ("POST", ":searchStream", "google_ads_search_stream.json")])
		with fake.patch():
			log = sync.run("Google Ads", "spend", "2026-10-06", "2026-10-06")
		self.assertEqual(frappe.db.get_value("RevOps Sync Log", log, ["status", "rows"]), ("Success", 2))
		search = fake.called(":searchStream")[0]
		self.assertIn("/v25/customers/1234567890/googleAds:searchStream", search["url"])
		self.assertEqual(search["headers"]["developer-token"], "dev")
		self.assertEqual(search["headers"]["login-customer-id"], "1112223333")
		self.assertEqual(search["headers"]["Authorization"], "Bearer ya29.test-token")
		self.assertIn("FROM ad_group", search["json"]["query"])
		row = frappe.get_all("Ad Spend Daily", filters={"platform_campaign_id": "111"}, fields=["spend", "spend_inr", "impressions", "platform", "ad_group"])[0]
		self.assertEqual((row.spend, row.spend_inr, row.impressions, row.platform), (3612.5, 3612.5, 1250, "Google Ads"))
		# Video campaigns are YouTube Ads in the model, though billed through Google Ads.
		self.assertEqual(frappe.db.get_value("Ad Spend Daily", {"platform_campaign_id": "112"}, "platform"), "YouTube Ads")

	def test_a_platform_error_is_a_failed_log_not_an_exception(self):
		integration("Google Ads", account_id="1234567890", developer_token="dev", **GOOGLE_OAUTH)

		def refuse(url, params, body):
			raise google.PlatformError("403 from googleads: DEVELOPER_TOKEN_NOT_APPROVED")

		with FakePlatform([("POST", "oauth2", "google_token.json"), ("POST", ":searchStream", refuse)]).patch():
			log = sync.run("Google Ads", "spend")
		status, error = frappe.db.get_value("RevOps Sync Log", log, ["status", "error"])
		self.assertEqual(status, "Failed")
		self.assertIn("DEVELOPER_TOKEN_NOT_APPROVED", error)

	def test_a_platform_nobody_connected_fails_the_run_saying_connect(self):
		integration("Google Ads", account_id="1234567890", developer_token="dev")
		with FakePlatform([]).patch():
			log = sync.run("Google Ads", "spend")
		self.assertIn("connect Google", frappe.db.get_value("RevOps Sync Log", log, "error"))

	def test_a_missing_developer_token_fails_the_run_saying_set(self):
		integration("Google Ads", account_id="1234567890", **GOOGLE_OAUTH)
		with FakePlatform([]).patch():
			log = sync.run("Google Ads", "spend")
		self.assertIn("set", frappe.db.get_value("RevOps Sync Log", log, "error"))

	def test_lead_form_webhook_creates_a_google_ads_lead_once(self):
		integration("Google Ads", webhook_key="secret-key")
		frappe.set_user("Guest")
		payload = fixture("google_lead_form_webhook.json")
		payload["lead_id"] = f"L-{unique()}"
		payload["user_column_data"][2]["string_value"] = f"prakash-{unique()}@rao-example.in"
		payload["user_column_data"][1]["string_value"] = "+91 9" + str(int(unique(), 16))[-9:].rjust(9, "0")
		first = google.receive_lead_form(dict(payload))
		second = google.receive_lead_form(dict(payload))
		frappe.set_user("Administrator")
		self.assertEqual(first["lead"], second["lead"])
		lead = frappe.get_doc("CRM Lead", first["lead"])
		self.assertEqual((lead.first_name, lead.last_name, lead.organization), ("Prakash", "Rao", "Rao Castings"))
		self.assertEqual((lead.source, lead.gclid), ("Google Ads", "GLF-1"))

	def test_lead_form_webhook_refuses_a_wrong_key(self):
		integration("Google Ads", webhook_key="secret-key")
		with self.assertRaises(frappe.AuthenticationError):
			google.receive_lead_form({**fixture("google_lead_form_webhook.json"), "google_key": "guess"})


class TestGoogleOrganic(ConnectorCase):
	def test_ga4_report_rows_become_daily_metrics_per_channel_group(self):
		integration("GA4", property_id="properties/444555", **GOOGLE_OAUTH)
		fake = FakePlatform([("POST", "oauth2", "google_token.json"), ("POST", ":runReport", "ga4_run_report.json")])
		with fake.patch():
			sync.run("GA4", "organic", "2026-10-06", "2026-10-06")
		self.assertIn("/v1beta/properties/444555:runReport", fake.called(":runReport")[0]["url"])
		value = frappe.db.get_value(
			"Organic Metric Daily", {"platform": "GA4", "entity": "Organic Search", "metric": "sessions", "date": "2026-10-06"}, "value"
		)
		self.assertEqual(value, 120)

	def test_a_daily_run_rereads_the_integrations_window(self):
		integration("Search Console", property_id="sc-domain:onebook.app", **GOOGLE_OAUTH)
		fake = FakePlatform([("POST", "searchAnalytics/query", "search_console_query.json")])
		with fake.patch():
			sync.run("Search Console", "organic", end="2026-10-10")
		self.assertEqual(fake.called("searchAnalytics/query")[0]["json"]["startDate"], "2026-10-08")

	def test_search_console_reads_every_page_of_rows(self):
		integration("Search Console", property_id="sc-domain:onebook.app", **GOOGLE_OAUTH)

		def answer(url, params, body):
			if body["startRow"] == 0:
				return {"rows": [{"keys": ["2026-10-06", f"/p{i}"], "clicks": 1} for i in range(3)]}
			return {"rows": [{"keys": ["2026-10-06", "/last"], "clicks": 1}]}

		fake = FakePlatform([("POST", "searchAnalytics/query", answer)])
		with patch("ob_revops.marketing.connectors.google.SEARCH_CONSOLE_PAGE", 3), fake.patch():
			sync.run("Search Console", "organic", "2026-10-06", "2026-10-06")
		self.assertEqual(frappe.db.count("Organic Metric Daily", {"platform": "Search Console", "entity_type": "page", "entity": "/last", "metric": "clicks"}), 1)
		self.assertEqual(len(fake.called("searchAnalytics/query")), 4)

	def test_search_console_rows_keep_query_clicks_and_position(self):
		integration("Search Console", property_id="sc-domain:onebook.app", **GOOGLE_OAUTH)
		fake = FakePlatform([("POST", "oauth2", "google_token.json"), ("POST", "searchAnalytics/query", "search_console_query.json")])
		with fake.patch():
			sync.run("Search Console", "organic", "2026-10-06", "2026-10-06")
		self.assertIn("sites/sc-domain%3Aonebook.app/searchAnalytics", fake.calls[1]["url"])
		position = frappe.db.get_value("Organic Metric Daily", {"entity": "erpnext implementation india", "metric": "position"}, "value")
		self.assertAlmostEqual(position, 6.4)

	def test_youtube_daily_views_are_stored_per_day(self):
		integration("YouTube", **GOOGLE_OAUTH)
		fake = FakePlatform([("POST", "oauth2", "google_token.json"), ("GET", "youtubeanalytics", "youtube_reports.json")])
		with fake.patch():
			sync.run("YouTube", "organic", "2026-10-06", "2026-10-07")
		self.assertEqual(fake.called("youtubeanalytics")[0]["params"]["ids"], "channel==MINE")
		views = frappe.get_all("Organic Metric Daily", filters={"platform": "YouTube", "metric": "views"}, pluck="value", order_by="date asc")
		self.assertEqual(views, [340, 280])


class TestMeta(ConnectorCase):
	def test_insights_follow_paging_count_leads_once_and_convert_usd(self):
		ensure_rate("USD", 83.5)
		integration("Meta Ads", account_id="act_998877", access_token="tok")
		fake = FakePlatform([("GET", "after=b", "meta_insights_page2.json"), ("GET", "act_998877/insights", "meta_insights_page1.json")])
		with fake.patch():
			log = sync.run("Meta Ads", "spend", "2026-10-07", "2026-10-07")
		self.assertEqual(frappe.db.get_value("RevOps Sync Log", log, "rows"), 2)
		first = fake.calls[0]
		self.assertEqual(first["params"]["level"], "ad")
		self.assertEqual(first["params"]["time_increment"], 1)
		self.assertIsNone(fake.calls[1]["params"])
		row = frappe.get_all("Ad Spend Daily", filters={"ad": "Video A"}, fields=["platform_leads", "spend_inr", "clicks"])[0]
		self.assertEqual(row.platform_leads, 3)
		self.assertEqual(row.clicks, 61)
		self.assertAlmostEqual(row.spend_inr, 12.40 * 83.5, places=2)

	def test_instagram_asks_for_views_as_a_total_value_per_day(self):
		integration("Instagram", property_id="17841400000000", access_token="tok")
		fake = FakePlatform([("GET", "17841400000000/insights", "instagram_insights.json")])
		with fake.patch():
			sync.run("Instagram", "organic", "2026-10-06", "2026-10-07")
		self.assertEqual(len(fake.calls), 2)
		self.assertIn("views", fake.calls[0]["params"]["metric"])
		self.assertEqual(fake.calls[0]["params"]["metric_type"], "total_value")
		self.assertEqual(frappe.db.count("Organic Metric Daily", {"platform": "Instagram", "metric": "views"}), 2)


class TestLinkedIn(ConnectorCase):
	def linkedin(self):
		return [
			("GET", "/rest/adAccounts/508123/adCampaigns", "linkedin_campaigns.json"),
			("GET", "/rest/adAccounts/508123", "linkedin_ad_account.json"),
			("GET", "/rest/adAnalytics", "linkedin_ad_analytics.json"),
			("GET", "/rest/leadFormResponses", "linkedin_lead_responses.json"),
			("GET", "/rest/leadForms/4455", "linkedin_lead_form.json"),
			("GET", "organizationalEntityShareStatistics", "linkedin_share_stats.json"),
			("GET", "organizationalEntityFollowerStatistics", "linkedin_follower_stats.json"),
		]

	def test_ad_analytics_uses_versioned_rest_and_names_campaigns(self):
		ensure_rate("EUR", 92.0)
		integration("LinkedIn Ads", account_id="508123", connected_token="tok", api_version="202609")
		fake = FakePlatform(self.linkedin())
		with fake.patch():
			sync.run("LinkedIn Ads", "spend", "2026-10-07", "2026-10-07")
		call = fake.called("/rest/adAnalytics")[0]
		self.assertEqual(call["headers"]["LinkedIn-Version"], "202609")
		self.assertEqual(call["headers"]["X-Restli-Protocol-Version"], "2.0.0")
		self.assertIn("accounts=List(urn:li:sponsoredAccount:508123)", unquote(call["url"]))
		self.assertIn("timeGranularity=DAILY", call["url"])
		row = frappe.get_all("Ad Spend Daily", fields=["platform_campaign_name", "currency", "spend_inr", "platform_leads", "date"])[0]
		self.assertEqual((row.platform_campaign_name, row.currency, str(row.date), row.platform_leads), ("ABM DK - CFOs", "EUR", "2026-10-07", 1))
		self.assertAlmostEqual(row.spend_inr, 85.2 * 92.0, places=2)

	def test_lead_gen_responses_become_linkedin_leads_once(self):
		integration("LinkedIn Ads", account_id="508123", connected_token="tok")
		frappe.db.delete("CRM Lead", {"platform_lead_id": "linkedin:e5c2a9e7-1111-2222-3333-abcdefabcdef"})
		frappe.db.delete("CRM Lead", {"email": "lars.nielsen@dk-example.com"})
		with FakePlatform(self.linkedin()).patch():
			sync.run("LinkedIn Ads", "leads", "2026-10-07", "2026-10-07")
			sync.run("LinkedIn Ads", "leads", "2026-10-07", "2026-10-07")
		leads = frappe.get_all("CRM Lead", filters={"email": "lars.nielsen@dk-example.com"}, fields=["first_name", "organization", "source", "marketing_consent"])
		self.assertEqual(len(leads), 1)
		self.assertEqual((leads[0].first_name, leads[0].organization, leads[0].source, leads[0].marketing_consent), ("Lars", "Nordic Pumps ApS", "LinkedIn Ads", 1))

	def test_page_statistics_write_impressions_and_follower_gains(self):
		integration("LinkedIn Page", property_id="7788", connected_token="tok")
		with FakePlatform(self.linkedin()).patch():
			sync.run("LinkedIn Page", "organic", "2026-10-06", "2026-10-06")
		self.assertEqual(frappe.db.get_value("Organic Metric Daily", {"platform": "LinkedIn Page", "metric": "impressionCount"}, "value"), 950)
		self.assertEqual(frappe.db.get_value("Organic Metric Daily", {"platform": "LinkedIn Page", "metric": "organicFollowerGain"}, "value"), 7)


class TestApollo(ConnectorCase):
	def test_enrichment_asks_by_company_domain_and_fills_only_empty_fields(self):
		integration("Apollo", api_key="apollo-key")
		if not frappe.db.exists("CRM Industry", "Manufacturing"):
			frappe.get_doc({"doctype": "CRM Industry", "industry": "Manufacturing"}).insert()
		lead = frappe.get_doc(
			{"doctype": "CRM Lead", "first_name": "Ole", "email": f"ole-{unique()}@nordicpumps-example.dk", "source": "ABM", "no_of_employees": "1-10", "organization": "Kept Name"}
		).insert()
		fake = FakePlatform([("GET", "/organizations/enrich", "apollo_org_enrich.json")])
		with fake.patch():
			apollo.enrich_lead(lead.name)
		call = fake.calls[0]
		self.assertEqual(call["params"], {"domain": "nordicpumps-example.dk"})
		self.assertEqual(call["headers"]["X-Api-Key"], "apollo-key")
		lead.reload()
		self.assertEqual((lead.industry, lead.no_of_employees, lead.organization), ("Manufacturing", "51-200", "Kept Name"))
		self.assertTrue(lead.enriched_on)

	def test_free_mail_leads_are_not_sent_to_apollo(self):
		integration("Apollo", api_key="apollo-key")
		lead = frappe.get_doc({"doctype": "CRM Lead", "first_name": "Gm", "email": f"x-{unique()}@gmail.com", "source": "ABM"}).insert()
		fake = FakePlatform([])
		with fake.patch():
			apollo.enrich_lead(lead.name)
		self.assertEqual(fake.calls, [])

	def test_push_to_sequence_creates_contacts_then_adds_them(self):
		integration("Apollo", api_key="apollo-key", account_id="mailbox-1")
		lead = frappe.get_doc({"doctype": "CRM Lead", "first_name": "Asha", "email": f"asha-{unique()}@example.com", "source": "ABM"}).insert()
		fake = FakePlatform([("POST", "/contacts", "apollo_contact.json"), ("POST", "/add_contact_ids", "apollo_add_to_sequence.json")])
		with fake.patch():
			result = apollo.push_to_sequence([lead.name], "seq-1")
		self.assertEqual(result["added"], 1)
		add = fake.called("/add_contact_ids")[0]["json"]
		self.assertEqual((add["contact_ids"], add["send_email_from_email_account_id"]), (["c-777"], "mailbox-1"))

	def test_replies_become_warm_cold_email_leads_and_rereads_change_nothing(self):
		frappe.db.delete("CRM Lead", {"email": "mette.holm@dk-example.com"})
		frappe.db.delete("Comment", {"content": ["like", "%apollo-reply:msg-1%"]})
		integration("Apollo", api_key="apollo-key")
		with FakePlatform([("GET", "/emailer_messages/search", "apollo_replies.json")]).patch():
			sync.run("Apollo", "replies")
			sync.run("Apollo", "replies")
		leads = frappe.get_all("CRM Lead", filters={"email": "mette.holm@dk-example.com"}, fields=["name", "source", "lead_temperature"])
		self.assertEqual(len(leads), 1)
		self.assertEqual((leads[0].source, leads[0].lead_temperature), ("Cold Email (Apollo)", "Warm"))
		self.assertEqual(frappe.db.count("Comment", {"reference_name": leads[0].name, "content": ["like", "%apollo-reply:msg-1%"]}), 1)


class TestScheduling(ConnectorCase):
	def test_daily_schedule_queues_only_enabled_integrations_daily_jobs(self):
		from unittest.mock import patch

		integration("Meta Ads", account_id="1", access_token="t")
		integration("GA4", property_id="1", enabled=0)
		with patch("frappe.enqueue") as enqueue:
			sync.run_daily()
		queued = {(c.kwargs["platform"], c.kwargs["job"]) for c in enqueue.call_args_list}
		self.assertIn(("Meta Ads", "spend"), queued)
		self.assertNotIn(("GA4", "organic"), queued)

	def test_integration_api_never_returns_secrets(self):
		integration("Meta Ads", account_id="1", access_token="very-secret")
		row = next(r for r in sync.get_integrations() if r["platform"] == "Meta Ads")
		self.assertTrue(row["credentials"]["access_token"])
		self.assertNotIn("very-secret", frappe.as_json(row))

	def test_saving_settings_without_a_new_secret_keeps_the_stored_one(self):
		integration("Meta Ads", account_id="1", access_token="keep-me")
		sync.save_integration("Meta Ads", {"account_id": "2", "access_token": ""})
		doc = frappe.get_doc("RevOps Integration", "Meta Ads")
		self.assertEqual((doc.account_id, doc.get_password("access_token")), ("2", "keep-me"))


class TestApolloCampaignPush(ConnectorCase):
	def test_a_campaigns_leads_with_email_are_pushed(self):
		integration("Apollo", api_key="apollo-key", account_id="mailbox-1")
		name = f"Push {unique()}"
		frappe.get_doc({"doctype": "UTM Campaign", "__newname": name}).insert()
		frappe.get_doc({"doctype": "CRM Lead", "first_name": "A", "email": f"a-{unique()}@example.com", "source": "ABM", "campaign": name}).insert()
		frappe.get_doc({"doctype": "CRM Lead", "first_name": "B", "mobile_no": "9876509876", "source": "ABM", "campaign": name}).insert()
		fake = FakePlatform([("POST", "/contacts", "apollo_contact.json"), ("POST", "/add_contact_ids", "apollo_add_to_sequence.json")])
		with fake.patch():
			result = apollo.push_campaign_to_sequence(name, "seq-1")
		self.assertEqual((result["added"], len(result["skipped"])), (1, 1))
