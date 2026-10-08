"""5.2 Funnel: Lead → MQL → SQL → Demo → Proposal → Won by lead-created month,
time spent in each stage, and the three attribution views side by side."""

import frappe

from ob_revops.insights.data import Reader
from ob_revops.insights.scope import month_of
from ob_revops.insights.stats import average, days_between, group_by, middle, ratio

DEMO_STAGE = "Demo / Process Audit"
PROPOSAL_STAGE = "Proposal Sent"
# Statuses off the main ladder: reaching them says nothing about progress.
OFF_LADDER = ("Lost", "On Hold")
STEPS = ("leads", "mqls", "sqls", "demos", "proposals", "won")
NO_TOUCH = "(no touch data)"
NOT_ASKED = "(not asked)"

LEAD_FIELDS = [
	"name",
	"creation",
	"mql",
	"converted",
	"source",
	"utm_source",
	"utm_medium",
	"first_touch_source",
	"first_touch_medium",
	"heard_about_us",
]


class Funnel:
	def __init__(self, scope):
		self.scope = scope
		self.reader = Reader(scope)

	def build(self):
		leads = self.reader.leads(LEAD_FIELDS)
		statuses = self.reader.deal_statuses()
		self.ladder = [s.name for s in statuses if s.type not in OFF_LADDER]
		won_statuses = {s.name for s in statuses if s.type == "Won"}
		deals = self.reader.deals_of_leads([lead.name for lead in leads], ["name", "status"])
		self.progress = self._progress(deals, won_statuses)
		return {
			"cohorts": self._cohorts(leads),
			"totals": self._counts(leads),
			"stage_time": {
				"leads": self._stage_time("CRM Lead", [lead.name for lead in leads], self._lead_order()),
				"deals": self._stage_time("CRM Deal", [d.name for d in deals], self.ladder),
			},
			"attribution": self._attribution(leads),
		}

	def _progress(self, deals, won_statuses):
		"""lead -> (furthest ladder index any of its deals reached, won?)."""
		seen = group_by(self.reader.status_logs("CRM Deal", [d.name for d in deals]), lambda r: r.parent)
		progress = {}
		for deal in deals:
			visited = {deal.status} | {s for r in seen.get(deal.name, []) for s in (r["from"], r.to) if s}
			furthest = max((self.ladder.index(s) for s in visited if s in self.ladder), default=-1)
			before = progress.get(deal.lead, (-1, False))
			progress[deal.lead] = (max(before[0], furthest), before[1] or deal.status in won_statuses)
		return progress

	def _counts(self, leads):
		demo = self._index(DEMO_STAGE)
		proposal = self._index(PROPOSAL_STAGE)
		reached = [self.progress.get(lead.name, (-1, False)) for lead in leads]
		counts = {
			"leads": len(leads),
			"mqls": sum(1 for lead in leads if lead.mql),
			"sqls": sum(1 for lead in leads if lead.converted or lead.name in self.progress),
			"demos": None if demo is None else sum(1 for far, _ in reached if far >= demo),
			"proposals": None if proposal is None else sum(1 for far, _ in reached if far >= proposal),
			"won": sum(1 for _, won in reached if won),
		}
		counts["rates"] = {step: ratio(counts[step], counts["leads"]) for step in STEPS[1:]}
		return counts

	def _cohorts(self, leads):
		by_month = group_by(leads, lambda lead: month_of(lead.creation))
		return [{"month": month, **self._counts(by_month.get(month, []))} for month in self.scope.months()]

	def _stage_time(self, doctype, names, order):
		rows = [r for r in self.reader.status_logs(doctype, names) if r.to_date and r["from"]]
		stages = []
		for stage, items in group_by(rows, lambda r: r["from"]).items():
			days = [r.duration / 86400 if r.duration else days_between(r.from_date, r.to_date) for r in items]
			stages.append(
				{"stage": stage, "transitions": len(items), "avg_days": average(days), "median_days": middle(days)}
			)
		rank = {name: idx for idx, name in enumerate(order)}
		return sorted(stages, key=lambda s: (rank.get(s["stage"], len(rank)), s["stage"]))

	def _attribution(self, leads):
		models = {
			"channel": lambda lead: lead.source or "Unattributed",
			"first_touch": lambda lead: _touch(lead.first_touch_source, lead.first_touch_medium) or _last_touch(lead),
			"last_touch": _last_touch,
			"self_reported": lambda lead: " ".join((lead.heard_about_us or "").lower().split()) or NOT_ASKED,
		}
		result = {}
		for model, key in models.items():
			rows = [{"key": k, **_strip_rates(self._counts(group))} for k, group in group_by(leads, key).items()]
			result[model] = sorted(rows, key=lambda r: (-r["leads"], r["key"]))
		return result

	def _index(self, stage):
		return self.ladder.index(stage) if stage in self.ladder else None

	def _lead_order(self):
		return frappe.get_all("CRM Lead Status", order_by="position asc", pluck="name")


def _touch(source, medium):
	if not source:
		return None
	return f"{source} / {medium}" if medium else source


def _last_touch(lead):
	return _touch(lead.utm_source, lead.utm_medium) or NO_TOUCH


def _strip_rates(counts):
	counts.pop("rates", None)
	for step in ("demos", "proposals"):
		counts.pop(step, None)
	return counts
