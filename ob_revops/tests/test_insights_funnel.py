from ob_revops.insights.funnel import Funnel
from ob_revops.tests.insights_fixtures import InsightsCase, write_log

LADDER = ["Meeting to Book", "Discovery Done", "Demo / Process Audit", "Proposal Sent", "Negotiation", "Ready to Close", "Won"]


def month(cohorts, key):
	return next(c for c in cohorts if c["month"] == key)


class TestFunnel(InsightsCase):
	def test_cohorts_follow_the_lead_created_month_not_the_close_month(self):
		won_lead = self.mql_lead(created="2026-07-03 10:00:00")
		self.deal(won_lead, created="2026-08-20 10:00:00", path=LADDER)
		demo_lead = self.mql_lead(created="2026-07-04 10:00:00")
		self.deal(demo_lead, path=[*LADDER[:3], "Lost"])
		self.lead(created="2026-07-05 10:00:00")
		self.lead(created="2026-08-05 10:00:00")

		cohorts = Funnel(self.scope(from_date="2026-07-01", to_date="2026-08-31")).build()["cohorts"]

		july = month(cohorts, "2026-07")
		self.assertEqual(
			[july[k] for k in ("leads", "mqls", "sqls", "demos", "proposals", "won")], [3, 2, 2, 2, 1, 1]
		)
		august = month(cohorts, "2026-08")
		self.assertEqual((august["leads"], august["won"]), (1, 0))

	def test_a_deal_counts_as_reaching_a_stage_it_skipped_past(self):
		lead = self.mql_lead()
		self.deal(lead, path=["Meeting to Book", "Proposal Sent"])

		july = month(Funnel(self.scope()).build()["cohorts"], "2026-07")

		self.assertEqual((july["demos"], july["proposals"]), (1, 1))

	def test_time_in_stage_averages_closed_intervals_from_the_log(self):
		first = self.lead()
		write_log("CRM Lead", first.name, ["New", "Attempting Contact", "Connected"], "2026-07-10", step_days=2)
		second = self.lead()
		write_log("CRM Lead", second.name, ["New", "Attempting Contact"], "2026-07-10", step_days=4)

		stages = Funnel(self.scope()).build()["stage_time"]["leads"]

		new = next(s for s in stages if s["stage"] == "New")
		self.assertEqual((new["transitions"], new["avg_days"], new["median_days"]), (2, 3, 3))
		attempting = next(s for s in stages if s["stage"] == "Attempting Contact")
		self.assertEqual(attempting["transitions"], 1)

	def test_attribution_shows_channel_first_last_and_self_reported_side_by_side(self):
		self.lead(source="Google Ads", utm_source="google", utm_medium="cpc", first_touch_source="youtube", first_touch_medium="organic")
		self.lead(source="Google Ads", utm_source="google", utm_medium="cpc", heard_about_us="Our Auditor ")
		self.lead(source="Cold Call", heard_about_us="our auditor")

		models = Funnel(self.scope()).build()["attribution"]

		def leads(model, key):
			return next(r["leads"] for r in models[model] if r["key"] == key)

		self.assertEqual(leads("channel", "Google Ads"), 2)
		self.assertEqual(leads("first_touch", "youtube / organic"), 1)
		# One touch only: first touch is the last touch.
		self.assertEqual(leads("first_touch", "google / cpc"), 1)
		self.assertEqual(leads("last_touch", "google / cpc"), 2)
		self.assertEqual(leads("last_touch", "(no touch data)"), 1)
		self.assertEqual(leads("self_reported", "our auditor"), 2)
