"""5.3 Sales: pipeline and forecast today, and how deals closed within the window."""

from frappe.utils import getdate, today

from ob_revops.insights.data import Reader
from ob_revops.insights.scope import month_of, strip_money
from ob_revops.insights.stats import average, group_by, middle, money, ratio

ACTIVE_TYPES = ("Open", "Ongoing")
PIPELINE_TYPES = (*ACTIVE_TYPES, "On Hold")
MONEY_KEYS = ("value", "weighted", "won_value", "avg_won_value", "per_day", "per_month")
NO_CLOSE_DATE = "(no close date)"

DEAL_FIELDS = [
	"name",
	"organization",
	"deal_owner",
	"status",
	"source",
	"lead",
	"probability",
	"deal_value",
	"expected_deal_value",
	"currency",
	"exchange_rate",
	"expected_closure_date",
	"closed_date",
	"next_step",
	"follow_up_on",
	"lost_reason",
	"competitor",
	"creation",
	"modified",
]


class Sales:
	def __init__(self, scope):
		self.scope = scope
		self.reader = Reader(scope)

	def build(self):
		statuses = self.reader.deal_statuses()
		self.types = {s.name: s.type for s in statuses}
		self.order = [s.name for s in statuses]
		self.default_probability = {s.name: s.probability or 0 for s in statuses}
		deals = self.reader.deals(DEAL_FIELDS)
		for deal in deals:
			deal.type = self.types.get(deal.status)
			deal.value = deal_value(deal)
		pipeline = [d for d in deals if d.type in PIPELINE_TYPES]
		closed = [d for d in deals if d.type in ("Won", "Lost") and self.scope.contains(closed_on(d))]
		won = [d for d in closed if d.type == "Won"]

		cycle = self._cycle(won)
		result = {
			"show_money": self.scope.show_money,
			"pipeline": self._pipeline(pipeline),
			"totals": self._totals(pipeline),
			"forecast": self._forecast([d for d in pipeline if d.type in ACTIVE_TYPES]),
			"win_rate": self._win_rate(closed),
			"cycle": cycle,
			"velocity": self._velocity([d for d in pipeline if d.type in ACTIVE_TYPES], closed, won, cycle),
			"lost_reasons": self._lost(closed, "lost_reason", "reason"),
			"competitors": self._lost(closed, "competitor", "competitor", skip_blank=True),
			"stalled": self._stalled(pipeline),
			"no_next_step": self._no_next_step(pipeline),
		}
		return result if self.scope.show_money else _without_money(result)

	def _weighted(self, deal):
		probability = deal.probability if deal.probability is not None else self.default_probability.get(deal.status, 0)
		return deal.value * (probability or 0) / 100

	def _pipeline(self, deals):
		rows = []
		for status, items in group_by(deals, lambda d: d.status).items():
			rows.append(
				{
					"stage": status,
					"type": self.types.get(status),
					"deals": len(items),
					"value": money(sum(d.value for d in items)),
					"weighted": money(sum(self._weighted(d) for d in items)),
				}
			)
		rank = {name: idx for idx, name in enumerate(self.order)}
		return sorted(rows, key=lambda r: rank.get(r["stage"], len(rank)))

	def _totals(self, deals):
		active = [d for d in deals if d.type in ACTIVE_TYPES]
		return {
			"open_deals": len(active),
			"on_hold": len(deals) - len(active),
			"value": money(sum(d.value for d in active)),
			"weighted": money(sum(self._weighted(d) for d in active)),
		}

	def _forecast(self, deals):
		by_month = group_by(deals, lambda d: month_of(d.expected_closure_date) or NO_CLOSE_DATE)
		rows = [
			{
				"month": month,
				"deals": len(items),
				"value": money(sum(d.value for d in items)),
				"weighted": money(sum(self._weighted(d) for d in items)),
			}
			for month, items in by_month.items()
		]
		return sorted(rows, key=lambda r: (r["month"] == NO_CLOSE_DATE, r["month"]))

	def _win_rate(self, closed):
		rows = []
		for source, items in group_by(closed, lambda d: d.source or "Unattributed").items():
			won = sum(1 for d in items if d.type == "Won")
			rows.append({"source": source, "won": won, "lost": len(items) - won, "win_rate": ratio(won, len(items))})
		won = sum(1 for d in closed if d.type == "Won")
		rows.sort(key=lambda r: (-(r["won"] + r["lost"]), r["source"]))
		return [*rows, {"source": "All", "won": won, "lost": len(closed) - won, "win_rate": ratio(won, len(closed))}]

	def _cycle(self, won):
		to_win = [(getdate(closed_on(d)) - getdate(d.creation)).days for d in won]
		leads = self.reader.leads_by_name({d.lead for d in won if d.lead}, ["creation"])
		lead_to_win = [
			(getdate(closed_on(d)) - getdate(leads[d.lead].creation)).days for d in won if d.lead in leads
		]
		return {
			"won": len(won),
			"avg_days_to_win": average(to_win),
			"median_days_to_win": middle(to_win),
			"avg_days_lead_to_win": average(lead_to_win),
			"won_value": money(sum(d.value for d in won)),
			"avg_won_value": money(average([d.value for d in won], places=2)),
		}

	def _velocity(self, active, closed, won, cycle):
		"""Open deals x average won value x win rate / days to win."""
		win_rate = ratio(len(won), len(closed))
		days = cycle["avg_days_to_win"]
		avg_value = cycle["avg_won_value"]
		per_day = None
		if win_rate is not None and days and avg_value is not None:
			per_day = money(len(active) * avg_value * win_rate / days)
		return {
			"open_deals": len(active),
			"win_rate": win_rate,
			"avg_won_value": avg_value,
			"avg_days_to_win": days,
			"per_day": per_day,
			"per_month": money(per_day * 30) if per_day is not None else None,
		}

	def _lost(self, closed, field, label, skip_blank=False):
		lost = [d for d in closed if d.type == "Lost" and (d.get(field) or not skip_blank)]
		rows = [
			{label: key, "deals": len(items), "value": money(sum(d.value for d in items))}
			for key, items in group_by(lost, lambda d: d.get(field) or "(no reason)").items()
		]
		return sorted(rows, key=lambda r: (-r["deals"], r[label]))

	def _stalled(self, pipeline):
		now = getdate(today())
		rows = [
			{
				**_card(d),
				"follow_up_on": d.follow_up_on,
				"follow_up_overdue": not d.follow_up_on or getdate(d.follow_up_on) < now,
			}
			for d in pipeline
			if d.type == "On Hold"
		]
		return sorted(rows, key=lambda r: str(r["follow_up_on"] or ""))

	def _no_next_step(self, pipeline):
		active = [d for d in pipeline if d.type in ACTIVE_TYPES and not (d.next_step or "").strip()]
		planned = self.reader.referenced_by_open_tasks("CRM Deal", [d.name for d in active])
		rows = [_card(d) for d in active if d.name not in planned]
		return sorted(rows, key=lambda r: str(r["modified"]))


def deal_value(deal):
	"""The deal's value in INR: deal_value, else CRM's expected value."""
	value = deal.get("deal_value") or deal.get("expected_deal_value") or 0
	if deal.get("currency") and deal.currency != "INR" and deal.get("exchange_rate"):
		value *= deal.exchange_rate
	return value


def closed_on(deal):
	return deal.closed_date or deal.modified


def _card(deal):
	return {
		"name": deal.name,
		"organization": deal.organization,
		"owner": deal.deal_owner,
		"status": deal.status,
		"value": money(deal.value),
		"modified": deal.modified,
	}


def _without_money(result):
	for key in ("pipeline", "forecast", "lost_reasons", "competitors", "stalled", "no_next_step"):
		for row in result[key]:
			strip_money(row, MONEY_KEYS)
	for key in ("totals", "cycle", "velocity"):
		strip_money(result[key], MONEY_KEYS)
	return result
