"""5.5 Activity and team: response speed, task discipline, hours, and a scorecard per rep."""

from collections import defaultdict

import frappe
from frappe.utils import get_datetime, now_datetime

from ob_revops.insights.data import OPEN_TASK_EXCLUDED, Reader, has_field
from ob_revops.insights.sales import closed_on, deal_value
from ob_revops.insights.scope import strip_money
from ob_revops.insights.stats import average, group_by, hours_between, middle, money, ratio

NO_OWNER = "(no owner)"
NO_ACTIVITY = "(no activity type)"
CONNECTED_CALL = "Completed"


class Activity:
	def __init__(self, scope):
		self.scope = scope
		self.reader = Reader(scope)

	def build(self):
		leads = self.reader.leads(["name", "lead_owner", "creation", "first_responded_on", "status", "mql"])
		done, overdue = self._tasks()
		calls = self.reader.calls()
		hours = self._hours()
		return {
			"show_money": self.scope.show_money,
			"speed_to_lead": self._speed(leads),
			"tasks": self._task_summary(done, overdue),
			"calls": {"total": len(calls), "connected": sum(1 for c in calls if c.status == CONNECTED_CALL)},
			"hours": hours,
			"scorecard": self._scorecard(leads, done, overdue, calls, hours),
		}

	def _speed(self, leads):
		waits = [
			hours_between(get_datetime(lead.creation), get_datetime(lead.first_responded_on))
			for lead in leads
			if lead.first_responded_on
		]
		return {
			"leads": len(leads),
			"responded": len(waits),
			"coverage": ratio(len(waits), len(leads)),
			"median_hours": middle(waits),
			"avg_hours": average(waits),
		}

	def _tasks(self):
		fields = ["name", "assigned_to", "status", "due_date", "modified", "task_type", "outcome"]
		# Done = marked Done within the window (CRM keeps no completion time, so
		# the last change stands in). Overdue is today's snapshot.
		done = self.reader.tasks(
			fields, [["status", "=", "Done"], ["modified", ">=", self.scope.start], ["modified", "<", self.scope.until]]
		)
		overdue = self.reader.tasks(
			fields, [["status", "not in", list(OPEN_TASK_EXCLUDED)], ["due_date", "<", now_datetime()]]
		)
		return done, overdue

	def _task_summary(self, done, overdue):
		summary = {"done": len(done), "overdue": len(overdue), "by_type": None, "by_outcome": None}
		if has_field("CRM Task", "task_type"):
			summary["by_type"] = _counts(done, "task_type")
		if has_field("CRM Task", "outcome"):
			summary["by_outcome"] = _counts(done, "outcome")
		return summary

	def _hours(self):
		"""Hours by person and activity from My Day blocks. Managers see the team, others themselves."""
		users = self.reader.team() if self.scope.show_money else [self.scope.user]
		entries = self.reader.time_entries(users)
		if entries is None:
			return {"available": False, "rows": []}
		totals = defaultdict(float)
		for e in entries:
			totals[(e.user, e.activity_type or NO_ACTIVITY)] += hours_between(get_datetime(e.from_time), get_datetime(e.to_time))
		rows = [{"user": user, "activity_type": kind, "hours": round(h, 2)} for (user, kind), h in totals.items()]
		return {"available": True, "rows": sorted(rows, key=lambda r: (r["user"], -r["hours"]))}

	def _scorecard(self, leads, done, overdue, calls, hours):
		won = self._won_deals()
		by_rep = {
			"leads": group_by(leads, lambda lead: lead.lead_owner or NO_OWNER),
			"done": group_by(done, lambda t: t.assigned_to or NO_OWNER),
			"overdue": group_by(overdue, lambda t: t.assigned_to or NO_OWNER),
			"calls": group_by(calls, lambda c: c.caller or c.receiver or NO_OWNER),
			"won": group_by(won, lambda d: d.deal_owner or NO_OWNER),
		}
		hours_by_rep = defaultdict(float)
		for row in hours["rows"]:
			hours_by_rep[row["user"]] += row["hours"]
		reps = set().union(*by_rep.values()) | set(hours_by_rep)
		names = dict(frappe.get_all("User", filters={"name": ["in", list(reps)]}, fields=["name", "full_name"], as_list=True))
		rows = [self._rep_row(rep, names.get(rep), by_rep, hours_by_rep) for rep in reps]
		return sorted(rows, key=lambda r: (r["owner"] == NO_OWNER, -r["leads"], r["owner"]))

	def _rep_row(self, rep, full_name, by_rep, hours_by_rep):
		leads = by_rep["leads"].get(rep, [])
		won = by_rep["won"].get(rep, [])
		speed = self._speed(leads)
		row = {
			"owner": rep,
			"full_name": full_name or rep,
			"leads": len(leads),
			"worked": sum(1 for lead in leads if lead.status != "New"),
			"mqls": sum(1 for lead in leads if lead.mql),
			"median_response_hours": speed["median_hours"],
			"tasks_done": len(by_rep["done"].get(rep, [])),
			"overdue": len(by_rep["overdue"].get(rep, [])),
			"calls": len(by_rep["calls"].get(rep, [])),
			"deals_won": len(won),
			"won_value": money(sum(deal_value(d) for d in won)),
			"hours": round(hours_by_rep.get(rep, 0), 1),
		}
		return row if self.scope.show_money else strip_money(row, ("won_value",))

	def _won_deals(self):
		won_statuses = {s.name for s in self.reader.deal_statuses() if s.type == "Won"}
		deals = self.reader.deals(
			["name", "deal_owner", "status", "closed_date", "modified", "deal_value", "expected_deal_value", "currency", "exchange_rate"],
			[["status", "in", list(won_statuses) or [""]]],
		)
		return [d for d in deals if self.scope.contains(closed_on(d))]


def _counts(rows, field):
	counts = defaultdict(int)
	for row in rows:
		counts[row.get(field) or "(not set)"] += 1
	return dict(sorted(counts.items(), key=lambda kv: -kv[1]))

