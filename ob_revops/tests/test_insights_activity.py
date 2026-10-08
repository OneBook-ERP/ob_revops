import frappe

from ob_revops.insights.activity import Activity
from ob_revops.tests.insights_fixtures import InsightsCase


class TestActivity(InsightsCase):
	def test_speed_to_lead_is_first_response_minus_creation(self):
		quick = self.lead(created="2026-07-10 10:00:00")
		slow = self.lead(created="2026-07-10 10:00:00")
		self.lead(created="2026-07-10 10:00:00")
		frappe.db.set_value("CRM Lead", quick.name, "first_responded_on", "2026-07-10 11:00:00")
		frappe.db.set_value("CRM Lead", slow.name, "first_responded_on", "2026-07-10 15:00:00")

		speed = Activity(self.scope()).build()["speed_to_lead"]

		self.assertEqual((speed["leads"], speed["responded"]), (3, 2))
		self.assertEqual((speed["median_hours"], speed["avg_hours"]), (3, 3))

	def test_tasks_done_and_overdue_per_rep(self):
		lead = self.lead()
		self.task(lead, status="Done", due="2026-07-11 10:00:00")
		self.task(lead, status="Todo", due="2026-01-01 10:00:00")
		self.task(lead, status="Todo", due="2099-01-01 10:00:00")

		reps = Activity(self.scope()).build()["scorecard"]

		me = next(r for r in reps if r["owner"] == self.owner)
		self.assertEqual((me["tasks_done"], me["overdue"]), (1, 1))
		self.assertEqual(me["leads"], 1)

	def test_hours_by_activity_come_from_time_entries(self):
		for start, end in (("10:00", "11:30"), ("14:00", "15:00")):
			frappe.get_doc(
				doctype="OB Time Entry",
				user=self.owner,
				from_time=f"2026-07-10 {start}:00",
				to_time=f"2026-07-10 {end}:00",
				title="Calls",
				activity_type=frappe.db.get_single_value("FCRM Settings", "crm_activity_type"),
			).insert(ignore_permissions=True)

		hours = Activity(self.scope()).build()["hours"]

		mine = [r for r in hours["rows"] if r["user"] == self.owner]
		self.assertEqual(sum(r["hours"] for r in mine), 2.5)
