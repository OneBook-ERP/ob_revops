"""Small worlds for the Insights tests.

Every test gets its own owner (and, where spend is involved, its own campaign),
and scopes its dashboard to it, so data other tests leave on the shared test
site never leaks into the numbers.
"""

from datetime import timedelta

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_datetime

from ob_revops.insights.scope import Scope


class InsightsCase(IntegrationTestCase):
	roles = ("Sales Manager",)

	def setUp(self):
		frappe.set_user("Administrator")
		self.suffix = frappe.generate_hash(length=6)
		self.owner = self.make_user(f"ins-{self.suffix}@example.com", *self.roles)

	def tearDown(self):
		frappe.set_user("Administrator")

	def make_user(self, email, *roles):
		user = frappe.get_doc(
			doctype="User", email=email, first_name="Insights", last_name=self.suffix, send_welcome_email=0
		).insert(ignore_permissions=True)
		user.add_roles("Sales User", *[r for r in roles if frappe.db.exists("Role", r)])
		return email

	def scope(self, **filters):
		filters.setdefault("from_date", "2026-01-01")
		filters.setdefault("to_date", "2026-12-31")
		filters.setdefault("owner", self.owner)
		return Scope(**filters)

	def lead(self, created="2026-07-10 10:00:00", **values):
		lead = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Lead",
				"last_name": frappe.generate_hash(length=5),
				"lead_owner": self.owner,
				"source": "Cold Call",
				**values,
			}
		).insert(ignore_permissions=True)
		backdate("CRM Lead", lead.name, created)
		return lead

	def mql_lead(self, **values):
		return self.lead(icp_fit="A - Ideal", lead_temperature="Hot", **values)

	def deal(self, lead=None, created="2026-07-15 10:00:00", path=None, **values):
		"""A deal that walked `path` (a list of statuses), one week per step."""
		path = path or ["Meeting to Book"]
		deal = frappe.get_doc(
			{
				"doctype": "CRM Deal",
				"deal_owner": self.owner,
				"source": lead.source if lead else "Cold Call",
				"lead": lead.name if lead else None,
				**values,
			}
		)
		deal.flags.ignore_mandatory = True
		deal.insert(ignore_permissions=True)
		frappe.db.set_value("CRM Deal", deal.name, "status", path[-1], update_modified=False)
		if lead:
			frappe.db.set_value("CRM Lead", lead.name, "converted", 1, update_modified=False)
		backdate("CRM Deal", deal.name, created)
		write_log("CRM Deal", deal.name, path, created)
		return deal

	def task(self, reference, status="Todo", due="2026-07-20 10:00:00", **values):
		task = frappe.get_doc(
			{
				"doctype": "CRM Task",
				"title": "Call",
				"reference_doctype": reference.doctype,
				"reference_docname": reference.name,
				"assigned_to": self.owner,
				"status": status,
				"due_date": due,
				**values,
			}
		).insert(ignore_permissions=True)
		return task

	def campaign(self, channel="Google Ads", **values):
		name = f"Ins {channel} {self.suffix}"
		frappe.get_doc(
			{"doctype": "UTM Campaign", "__newname": name, "slug": frappe.scrub(name), "channel": channel, **values}
		).insert(ignore_permissions=True)
		return name

	def spend(self, campaign, date="2026-07-05", platform="Google Ads", **values):
		if not frappe.db.table_exists("Ad Spend Daily"):
			self.skipTest("Ad Spend Daily is not installed yet (marketing area)")
		row = frappe.get_doc(
			{
				"doctype": "Ad Spend Daily",
				"date": date,
				"platform": platform,
				"campaign": campaign,
				"platform_campaign_id": frappe.generate_hash(length=8),
				"currency": "INR",
				**values,
			}
		)
		row.insert(ignore_permissions=True)
		return row


def backdate(doctype, name, moment):
	frappe.db.set_value(doctype, name, {"creation": moment, "modified": moment}, update_modified=False)


def write_log(doctype, name, path, start, step_days=7):
	"""Replace the status history with `path`, one step every `step_days`."""
	frappe.db.delete("CRM Status Change Log", {"parent": name, "parenttype": doctype})
	moment = get_datetime(start)
	for idx, status in enumerate(path):
		following = path[idx + 1] if idx + 1 < len(path) else ""
		to_date = moment + timedelta(days=step_days) if following else None
		frappe.get_doc(
			{
				"doctype": "CRM Status Change Log",
				"parent": name,
				"parenttype": doctype,
				"parentfield": "status_change_log",
				"idx": idx + 1,
				"from": status,
				"from_date": moment,
				"to": following,
				"to_date": to_date,
				"duration": (to_date - moment).total_seconds() if to_date else None,
			}
		).db_insert()
		moment = to_date or moment

