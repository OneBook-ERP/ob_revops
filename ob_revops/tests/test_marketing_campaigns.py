import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.marketing import campaigns, content


def unique():
	return frappe.generate_hash(length=6)


class CampaignCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.name = f"Camp {unique()}"
		campaigns.save_campaign({"name": self.name, "channel": "Google Ads", "campaign_status": "Live", "offer": "Process Audit", "landing_page": "https://onebook.app/audit"})

	def lead(self, **values):
		return frappe.get_doc(
			{"doctype": "CRM Lead", "first_name": "Camp", "email": f"camp-{unique()}@example.com", "source": "Google Ads", "offer": "Process Audit", "campaign": self.name, **values}
		).insert()


class TestCampaigns(CampaignCase):
	def test_list_counts_leads_mqls_and_spend_per_campaign(self):
		self.lead()
		self.lead(icp_fit="A - Ideal", lead_temperature="Hot")
		frappe.get_doc({"doctype": "Ad Spend Daily", "date": "2026-10-07", "platform": "Google Ads", "platform_campaign_id": f"x-{unique()}", "campaign": self.name, "spend": 1000}).insert()
		row = next(r for r in campaigns.get_campaigns() if r["name"] == self.name)
		self.assertEqual((row["leads"], row["mqls"], row["spend_inr"]), (2, 1, 1000))
		self.assertEqual(row["cpl"], 500)
		self.assertEqual(row["campaign_status"], "Live")

	def test_moving_a_card_changes_the_campaign_status(self):
		campaigns.set_status(self.name, "Paused")
		self.assertEqual(frappe.db.get_value("UTM Campaign", self.name, "campaign_status"), "Paused")
		with self.assertRaises(frappe.ValidationError):
			campaigns.set_status(self.name, "Exploded")

	def test_detail_has_leads_deals_spend_by_platform_and_linked_tasks(self):
		lead = self.lead()
		frappe.get_doc({"doctype": "Ad Spend Daily", "date": "2026-10-07", "platform": "Google Ads", "platform_campaign_id": f"y-{unique()}", "campaign": self.name, "spend": 400, "clicks": 20}).insert()
		task = frappe.get_doc({"doctype": "Task", "subject": f"Landing page copy {unique()}", "context_doctype": "UTM Campaign", "context_record": self.name}).insert()
		detail = campaigns.get_campaign(self.name)
		self.assertEqual(detail["campaign"]["offer"], "Process Audit")
		self.assertEqual([l["name"] for l in detail["leads"]], [lead.name])
		self.assertEqual(detail["spend"][0]["platform"], "Google Ads")
		self.assertEqual(detail["spend"][0]["spend_inr"], 400)
		self.assertIn(task.name, [t["name"] for t in detail["tasks"]])

	def test_spend_is_hidden_from_people_without_money_access(self):
		user = f"camp-{unique()}@example.com"
		frappe.get_doc(doctype="User", email=user, first_name="Rep", send_welcome_email=0).insert(ignore_permissions=True).add_roles("Sales User")
		frappe.set_user(user)
		detail = campaigns.get_campaign(self.name)
		self.assertIsNone(detail["spend"])
		row = next(r for r in campaigns.get_campaigns() if r["name"] == self.name)
		self.assertIsNone(row["spend_inr"])

	def test_new_campaign_gets_a_slug_for_its_utm_links(self):
		self.assertEqual(frappe.db.get_value("UTM Campaign", self.name, "slug"), frappe.utils.slug(self.name))


class TestContent(CampaignCase):
	def test_calendar_lists_content_tasks_in_the_month(self):
		piece = content.save_content({"subject": f"Video {unique()}", "content_channel": "YouTube", "publish_date": "2026-10-15", "content_utm": f"vid-{unique()}"})
		other = content.save_content({"subject": f"Post {unique()}", "content_channel": "LinkedIn", "publish_date": "2026-11-02"})
		names = [item["name"] for item in content.get_calendar("2026-10")["scheduled"]]
		self.assertIn(piece, names)
		self.assertNotIn(other, names)

	def test_unscheduled_content_is_listed_separately(self):
		piece = content.save_content({"subject": f"Idea {unique()}", "content_channel": "Blog"})
		self.assertIn(piece, [item["name"] for item in content.get_calendar("2026-10")["unscheduled"]])

	def test_leads_are_credited_to_the_piece_their_utm_content_names(self):
		tag = f"vid-{unique()}"
		piece = content.save_content({"subject": "ERPNext for manufacturers", "content_channel": "YouTube", "publish_date": "2026-10-01", "content_utm": tag})
		self.lead(utm_content=tag, icp_fit="A - Ideal", lead_temperature="Hot")
		self.lead(utm_content="something-else")
		row = next(r for r in content.content_leads()["pieces"] if r["name"] == piece)
		self.assertEqual((row["leads"], row["mqls"]), (1, 1))

	def test_self_reported_sources_are_counted(self):
		self.lead(heard_about_us="YouTube video")
		self.lead(heard_about_us="youtube video ")
		answers = {r["answer"]: r["leads"] for r in content.content_leads()["self_reported"]}
		self.assertGreaterEqual(answers.get("youtube video", 0), 2)


class TestCampaignOptions(CampaignCase):
	def test_options_offer_statuses_channels_offers_campaigns_and_users(self):
		options = campaigns.get_options()
		self.assertEqual(options["statuses"], ["Planned", "Live", "Paused", "Done"])
		self.assertIn("Process Audit", options["offers"])
		self.assertIn(self.name, options["campaigns"])
		self.assertIn("Administrator", [u["name"] for u in options["users"]])
