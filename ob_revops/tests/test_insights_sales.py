import frappe

from ob_revops.insights.sales import Sales
from ob_revops.tests.insights_fixtures import InsightsCase


def stage(rows, name):
	return next(r for r in rows if r["stage"] == name)


class TestSales(InsightsCase):
	def deal_with(self, path, created="2026-07-15 10:00:00", **values):
		deal = self.deal(path=path, created=created)
		if values:
			frappe.db.set_value("CRM Deal", deal.name, values, update_modified=False)
		return deal

	def test_pipeline_by_stage_weights_value_by_probability(self):
		self.deal_with(["Proposal Sent"], deal_value=100000, probability=50)
		self.deal_with(["Proposal Sent"], deal_value=200000, probability=50)
		self.deal_with(["Won"], deal_value=900000, probability=100)

		result = Sales(self.scope()).build()

		proposal = stage(result["pipeline"], "Proposal Sent")
		self.assertEqual((proposal["deals"], proposal["value"], proposal["weighted"]), (2, 300000, 150000))
		self.assertNotIn("Won", [r["stage"] for r in result["pipeline"]])
		self.assertEqual(result["totals"]["weighted"], 150000)

	def test_win_rate_by_source_counts_deals_closed_in_the_range(self):
		self.deal_with(["Won"], closed_date="2026-07-20")
		self.deal_with(["Lost"], closed_date="2026-07-21", lost_reason="Pricing")
		self.deal_with(["Lost"], closed_date="2025-01-01", lost_reason="Pricing")

		result = Sales(self.scope(from_date="2026-07-01", to_date="2026-07-31")).build()

		cold = next(r for r in result["win_rate"] if r["source"] == "Cold Call")
		self.assertEqual((cold["won"], cold["lost"], cold["win_rate"]), (1, 1, 0.5))

	def test_cycle_length_and_velocity(self):
		self.deal_with(["Won"], created="2026-07-01 10:00:00", closed_date="2026-07-31", deal_value=600000)
		self.deal_with(["Lost"], created="2026-07-01 10:00:00", closed_date="2026-07-11", lost_reason="Pricing")
		self.deal_with(["Negotiation"], deal_value=100)

		result = Sales(self.scope()).build()

		self.assertEqual(result["cycle"]["avg_days_to_win"], 30)
		# 1 open deal x ₹6,00,000 average win x 50% win rate / 30 days.
		self.assertEqual(result["velocity"]["per_day"], 10000)

	def test_lost_reasons_and_competitor_losses(self):
		self.deal_with(["Lost"], closed_date="2026-07-20", lost_reason="Competition", competitor="Zoho")
		self.deal_with(["Lost"], closed_date="2026-07-20", lost_reason="Competition", competitor="Zoho")
		self.deal_with(["Lost"], closed_date="2026-07-20", lost_reason="Pricing")

		result = Sales(self.scope()).build()

		self.assertEqual(next(r["deals"] for r in result["lost_reasons"] if r["reason"] == "Competition"), 2)
		self.assertEqual(result["competitors"], [{"competitor": "Zoho", "deals": 2, "value": 0}])

	def test_stalled_deals_and_deals_without_a_next_step(self):
		stalled = self.deal_with(["Discovery Done", "Stalled"], follow_up_on="2026-01-01")
		planned = self.deal_with(["Discovery Done"])
		self.task(planned)
		noted = self.deal_with(["Discovery Done"], next_step="Send case study")
		bare = self.deal_with(["Discovery Done"])
		done_only = self.deal_with(["Discovery Done"])
		self.task(done_only, status="Done")

		result = Sales(self.scope()).build()

		self.assertEqual([d["name"] for d in result["stalled"]], [stalled.name])
		self.assertTrue(result["stalled"][0]["follow_up_overdue"])
		self.assertEqual(sorted(d["name"] for d in result["no_next_step"]), sorted([bare.name, done_only.name]))
		self.assertNotIn(noted.name, [d["name"] for d in result["no_next_step"]])
