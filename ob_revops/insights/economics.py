"""5.4 Unit economics: what a customer costs to win and what one is worth.

Money only — people without a manager role get nothing from this tab.
"""

import frappe
from frappe.utils import flt, getdate

from ob_revops.insights.data import Reader, has_field
from ob_revops.insights.marketing import paid_spend
from ob_revops.insights.sales import closed_on
from ob_revops.insights.scope import month_of
from ob_revops.insights.stats import cost_per, group_by, money, ratio

# Used until someone fills the RevOps settings in; the page says when it does.
DEFAULT_CHURN = 2.0
DEFAULT_MARGIN = 70.0
EXISTING_GROUP = "Existing"

DEAL_FIELDS = [
	"name",
	"organization",
	"status",
	"source",
	"closed_date",
	"modified",
	"hosting_mrr",
	"implementation_fee",
	"support_amc",
	"churned",
	"churned_on",
	"expansion_of",
]


class Economics:
	def __init__(self, scope):
		self.scope = scope
		self.reader = Reader(scope)
		self.notes = []

	def build(self):
		if not self.scope.show_money:
			return {"show_money": False}
		assumptions = self._assumptions()
		groups, _paid = self.reader.source_groups()
		won_statuses = {s.name for s in self.reader.deal_statuses() if s.type == "Won"}
		won = [d for d in self.reader.deals(DEAL_FIELDS) if d.status in won_statuses]
		in_window = [d for d in won if self.scope.contains(closed_on(d))]
		new = [d for d in in_window if not _is_upsell(d, groups)]

		spend_rows = paid_spend(self.scope, self.reader, self.notes)
		spend = None if spend_rows is None else sum(r.spend or 0 for r in spend_rows)
		customers = len({d.organization or d.name for d in new})
		new_mrr = sum(flt(d.hosting_mrr) for d in new)
		costs = self._costs(assumptions)
		blended = None
		if costs is not None:
			blended = cost_per((spend or 0) + costs["tools_cost"] + costs["team_cost"], customers)
		mrr_each = ratio(new_mrr, customers, places=2)
		margin, churn = assumptions["gross_margin"] / 100, assumptions["monthly_churn"] / 100
		ltv = money(mrr_each * margin / churn) if mrr_each and churn else None
		cac = blended if blended is not None else cost_per(spend, customers)
		return {
			"show_money": True,
			"assumptions": assumptions,
			"new_customers": customers,
			"ad_spend": money(spend),
			**(costs or {"tools_cost": None, "team_cost": None, "team_hours": None}),
			"paid_cac": cost_per(spend, customers),
			"blended_cac": blended,
			"payback_months": ratio(cac, mrr_each * margin, places=1) if cac and mrr_each else None,
			"ltv": ltv,
			"ltv_to_cac": ratio(ltv, cac, places=1) if ltv and cac else None,
			"new_mrr": money(new_mrr),
			"expansion_mrr": money(sum(flt(d.hosting_mrr) for d in in_window if _is_upsell(d, groups))),
			"arr": money(12 * sum(flt(d.hosting_mrr) for d in won if self._live_at_end(d))),
			"implementation_revenue": money(sum(flt(d.implementation_fee) for d in in_window)),
			"support_amc": money(sum(flt(d.support_amc) for d in in_window)),
			"by_month": self._by_month(new, spend_rows),
			"notes": self.notes,
		}

	def _costs(self, assumptions):
		"""Tools and team cost; only meaningful for the whole business."""
		if self.scope.sliced:
			self.notes.append("Blended CAC needs the whole business: clear the channel, campaign and owner filters.")
			return None
		team = self.reader.submitted_time_cost(assumptions["activity_types"]) or {"hours": 0, "cost": 0}
		return {
			"tools_cost": money(assumptions["tools_cost_monthly"] * 12 / 365 * self.scope.days),
			"team_cost": money(team["cost"]),
			"team_hours": round(team["hours"], 1),
		}

	def _assumptions(self):
		def setting(field):
			return frappe.db.get_single_value("FCRM Settings", field) if has_field("FCRM Settings", field) else None

		churn, margin = setting("insights_monthly_churn"), setting("insights_gross_margin")
		if not churn or not margin:
			self.notes.append(
				f"Using default churn {DEFAULT_CHURN}%/month and gross margin {DEFAULT_MARGIN}% "
				"until they are set in FCRM Settings → RevOps."
			)
		extra = [t.strip() for t in (setting("insights_activity_types") or "").splitlines() if t.strip()]
		crm_type = setting("crm_activity_type")
		return {
			"monthly_churn": flt(churn) or DEFAULT_CHURN,
			"gross_margin": flt(margin) or DEFAULT_MARGIN,
			"tools_cost_monthly": flt(setting("insights_tools_cost_monthly")),
			"activity_types": sorted({*extra, *([crm_type] if crm_type else [])}),
		}

	def _live_at_end(self, deal):
		if getdate(closed_on(deal)) > self.scope.end:
			return False
		return not (deal.get("churned") and deal.get("churned_on") and getdate(deal.churned_on) <= self.scope.end)

	def _by_month(self, new, spend_rows):
		by_month = group_by(new, lambda d: month_of(closed_on(d)))
		rows = []
		for month in self.scope.months():
			items = by_month.get(month, [])
			customers = len({d.organization or d.name for d in items})
			rows.append(
				{
					"month": month,
					"new_customers": customers,
					"new_mrr": money(sum(flt(d.hosting_mrr) for d in items)),
					"implementation_revenue": money(sum(flt(d.implementation_fee) for d in items)),
				}
			)
		return rows


def _is_upsell(deal, groups):
	return groups.get(deal.source) == EXISTING_GROUP or bool(deal.get("expansion_of"))
