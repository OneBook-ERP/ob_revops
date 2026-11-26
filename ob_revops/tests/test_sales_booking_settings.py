import frappe
from frappe.tests import IntegrationTestCase

from ob_revops.foundations import team
from ob_revops.sales import demos
from ob_revops.tests.booking_fixtures import make_host, make_type
from ob_revops.tests.sales_fixtures import make_user


class TestMeetingTypeSettings(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_a_sales_user_cannot_save_meeting_types(self):
		frappe.set_user(make_user("mt-rep", "Sales User"))
		with self.assertRaises(frappe.PermissionError):
			demos.save_meeting_type({"title": "X", "slug": "x-type", "host_mode": "Round robin"})

	def test_saving_hosts_keeps_their_order(self):
		a, b, c = make_host(), make_host(), make_host()
		name = demos.save_meeting_type(
			{
				"title": "Strategy Call",
				"slug": f"strategy-{frappe.generate_hash(length=5)}",
				"host_mode": "Group",
				"hosts": [c, a, b],
				"also_invite": [a],
				"minutes": 45,
			}
		)
		saved = next(row for row in demos.get_meeting_types()["types"] if row["name"] == name)
		self.assertEqual(saved["hosts"], [c, a, b])
		self.assertEqual(saved["also_invite"], [a])
		self.assertEqual(saved["minutes"], 45)

	def test_editing_keeps_what_was_not_sent(self):
		meeting = make_type(hosts=[make_host()], pitch="Keep me")
		demos.save_meeting_type({"title": "Renamed"}, name=meeting.name)
		self.assertEqual(frappe.db.get_value("Meeting Type", meeting.name, ["title", "pitch"]), ("Renamed", "Keep me"))

	def test_embed_snippet_uses_the_public_url(self):
		meeting = make_type(hosts=[])
		frappe.db.set_single_value("FCRM Settings", "booking_public_base_url", "https://onebook.app")
		try:
			snippet = demos.embed_snippet(meeting.name)
		finally:
			frappe.db.set_single_value("FCRM Settings", "booking_public_base_url", None)
		self.assertIn(f'src="https://onebook.app/book/{meeting.slug}"', snippet)
		self.assertIn("onebook-booking-height", snippet)


class TestHostHours(IntegrationTestCase):
	def test_host_hours_round_trip(self):
		host = make_host()
		days = [{"weekday": "Mon", "starts": "09:30:00", "ends": "17:00:00"}, {"weekday": "Sat", "starts": "10:00:00", "ends": "13:00:00"}]
		team.save_host_hours(host, days)
		self.assertEqual(
			[(d["weekday"], str(d["starts"]), str(d["ends"])) for d in team.get_host_hours(host)["days"]],
			[("Mon", "9:30:00", "17:00:00"), ("Sat", "10:00:00", "13:00:00")],
		)

	def test_no_hours_means_the_site_default(self):
		host = make_host()
		self.assertTrue(team.get_host_hours(host)["uses_default"])
		team.save_host_hours(host, [])
		self.assertTrue(team.get_host_hours(host)["uses_default"])

	def test_hours_must_end_after_they_start(self):
		with self.assertRaises(frappe.ValidationError):
			team.save_host_hours(make_host(), [{"weekday": "Mon", "starts": "17:00:00", "ends": "09:00:00"}])

	def test_only_managers_set_hours(self):
		frappe.set_user(make_user("hours-rep", "Sales User"))
		try:
			with self.assertRaises(frappe.PermissionError):
				team.save_host_hours("someone@example.com", [])
		finally:
			frappe.set_user("Administrator")
