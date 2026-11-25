from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, get_datetime

from ob_revops.marketing import whatsapp_activity
from ob_revops.marketing.whatsapp_activity import bursts, get_activities

START = get_datetime("2026-11-20 10:00:00")


def message(minutes, direction="Incoming", text="hi", status="delivered", name=None, sender="Asha"):
	return frappe._dict(
		name=name or frappe.generate_hash(length=8),
		type=direction,
		creation=add_to_date(START, minutes=minutes),
		message=text,
		message_type="Manual",
		content_type="text",
		status=status,
		from_name=sender if direction == "Incoming" else "You",
		template=None,
	)


class TestBursts(IntegrationTestCase):
	def test_messages_close_together_are_one_burst(self):
		rows = [message(0), message(5, "Outgoing"), message(20)]
		(burst,) = bursts(rows, is_lead=True)
		self.assertEqual(burst["activity_type"], "whatsapp")
		self.assertEqual(burst["data"]["count"], 3)
		self.assertEqual((burst["data"]["sent"], burst["data"]["received"]), (1, 2))

	def test_a_gap_of_more_than_half_an_hour_starts_a_new_burst(self):
		rows = [message(0), message(10), message(41), message(45)]
		self.assertEqual([b["data"]["count"] for b in bursts(rows, is_lead=True)], [2, 2])

	def test_a_burst_sits_in_the_timeline_at_its_last_message(self):
		rows = [message(0, text="first"), message(12, "Outgoing", text="last one")]
		(burst,) = bursts(rows, is_lead=False)
		self.assertEqual(get_datetime(burst["creation"]), rows[-1].creation)
		self.assertEqual(burst["data"]["preview"], "last one")
		self.assertEqual(burst["data"]["preview_from"], "You")
		self.assertFalse(burst["is_lead"])

	def test_a_template_previews_its_rendered_text(self):
		row = message(0, "Outgoing", text="")
		row.update(message_type="Template", template="Hello Asha, your demo is at 4 pm")
		(burst,) = bursts([row], is_lead=True)
		self.assertEqual(burst["data"]["preview"], "Hello Asha, your demo is at 4 pm")

	def test_media_without_text_previews_its_kind(self):
		row = message(0, text="")
		row.update(content_type="image")
		(burst,) = bursts([row], is_lead=True)
		self.assertEqual(burst["data"]["preview"], "Image")

	def test_each_burst_has_a_stable_name(self):
		rows = [message(0, name="m1"), message(50, name="m2")]
		self.assertEqual([b["name"] for b in bursts(rows, is_lead=True)], ["whatsapp-m1", "whatsapp-m2"])


class TestActivityFeed(IntegrationTestCase):
	def lead(self):
		return frappe.get_doc(
			doctype="CRM Lead", first_name="Chat", last_name=frappe.generate_hash(length=5), source="Cold Call"
		).insert(ignore_permissions=True)

	def test_the_feed_adds_whatsapp_to_crms_own_activities(self):
		lead = self.lead()
		rows = [message(0), message(3, "Outgoing")]
		with patch.object(whatsapp_activity, "messages", return_value=rows) as fetched:
			activities, calls, notes, tasks, attachments = get_activities(lead.name)
		fetched.assert_called_once_with("CRM Lead", lead.name)
		kinds = [a["activity_type"] for a in activities]
		self.assertIn("creation", kinds)
		self.assertEqual(kinds.count("whatsapp"), 1)

	def test_without_onechat_the_feed_is_crms_own(self):
		lead = self.lead()
		with patch.object(whatsapp_activity, "installed", return_value=False):
			activities = get_activities(lead.name)[0]
		self.assertNotIn("whatsapp", [a["activity_type"] for a in activities])

	def test_a_chat_that_cannot_be_read_leaves_the_feed_intact(self):
		lead = self.lead()
		with (
			patch.object(whatsapp_activity, "installed", return_value=True),
			patch.object(whatsapp_activity, "onechat_messages", side_effect=frappe.PermissionError),
		):
			activities = get_activities(lead.name)[0]
		self.assertNotIn("whatsapp", [a["activity_type"] for a in activities])
