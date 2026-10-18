"""5.1 Marketing: what each channel, campaign, platform and offer brought in, and at what cost."""

from collections import defaultdict

from ob_revops.insights.data import Reader
from ob_revops.insights.scope import strip_money
from ob_revops.insights.stats import cost_per, group_by, money, ratio

# Ad platforms whose name differs from the lead source they feed.
PLATFORM_CHANNELS = {"YouTube": "YouTube Ads", "Other": "Other ad spend"}
# Organic platform -> the lead sources it explains.
ORGANIC_SOURCES = {
	"GA4": ["Website - Search", "Website - Direct", "Website - Unattributed"],
	"Search Console": ["Website - Search"],
	"YouTube": ["YouTube"],
	"Instagram": ["Instagram"],
	"LinkedIn Page": ["LinkedIn Organic"],
}
HEADLINE_METRICS = {"GA4": "sessions", "Search Console": "clicks", "YouTube": "views"}
# Connectors store each platform broken down several ways (Search Console by page and
# by query, GA4 by channel and landing page); totals come from one breakdown only.
TOTALS_BREAKDOWN = {
	"GA4": "channel_group",
	"Search Console": "page",
	"YouTube": "channel",
	"Instagram": "account",
	"LinkedIn Page": "organization",
}
# Rates and averages: worked out from the totals, never added up.
NOT_ADDITIVE = ("ctr", "position")
# Shown beside the headline, as (metric, label, format).
DETAIL_METRICS = {
	"GA4": [("totalusers", "users", "{:,.0f}"), ("keyevents", "key events", "{:,.0f}")],
	"Search Console": [("impressions", "impressions", "{:,.0f}"), ("ctr", "CTR", "{:.1%}"), ("position", "avg position", "{}")],
	"YouTube": [
		("estimatedminuteswatched", "minutes watched", "{:,.0f}"),
		("subscribersgained", "subscribers gained", "{:,.0f}"),
		("likes", "likes", "{:,.0f}"),
	],
	"LinkedIn Page": [("impressioncount", "impressions", "{:,.0f}"), ("organicfollowergain", "followers gained", "{:,.0f}")],
}
MONEY_KEYS = ("spend", "cpl", "cost_per_mql", "cpc", "cpm", "budget", "target_cpl")
NO_CAMPAIGN = "(no campaign)"
NO_OFFER = "(no offer)"


class Marketing:
	def __init__(self, scope):
		self.scope = scope
		self.reader = Reader(scope)
		self.notes = []

	def build(self):
		leads = self.reader.leads(["name", "source", "campaign", "offer", "mql", "converted"])
		self.groups, _paid = self.reader.source_groups()
		self.won = self._won_leads(leads)
		spend = paid_spend(self.scope, self.reader, self.notes)
		result = {
			"show_money": self.scope.show_money,
			"has_spend_data": spend is not None,
			"totals": self._row(leads, self._total(spend)),
			"by_channel": self._by_channel(leads, spend),
			"by_campaign": self._by_campaign(leads, spend),
			"platforms": self._platforms(leads, spend),
			"organic": self._organic(leads),
			"offers": self._offers(leads),
			"notes": self.notes,
		}
		if not self.scope.show_money:
			for rows in (result["by_channel"], result["by_campaign"], result["platforms"] or []):
				for row in rows:
					strip_money(row, MONEY_KEYS)
			strip_money(result["totals"], MONEY_KEYS)
		return result

	def _row(self, leads, spend):
		mqls = sum(1 for lead in leads if lead.mql)
		return {
			"leads": len(leads),
			"mqls": mqls,
			"mql_rate": ratio(mqls, len(leads)),
			"sqls": sum(1 for lead in leads if lead.converted),
			"won": sum(1 for lead in leads if lead.name in self.won),
			"spend": money(spend),
			"cpl": cost_per(spend, len(leads)),
			"cost_per_mql": cost_per(spend, mqls),
		}

	def _by_channel(self, leads, spend):
		by_source = group_by(leads, lambda lead: lead.source or "Unattributed")
		spent = _sum_by(spend, "channel")
		rows = []
		for channel in set(by_source) | set(spent):
			row = self._row(by_source.get(channel, []), spent.get(channel) if spend is not None else None)
			rows.append({"channel": channel, "channel_group": self.groups.get(channel, "Unknown"), **row})
		return sorted(rows, key=lambda r: (-r["leads"], r["channel"]))

	def _by_campaign(self, leads, spend):
		by_campaign = group_by(leads, lambda lead: lead.campaign or NO_CAMPAIGN)
		spent = _sum_by(spend, "campaign", NO_CAMPAIGN)
		records = self.reader.campaigns((set(by_campaign) | set(spent)) - {NO_CAMPAIGN})
		rows = []
		for name in set(by_campaign) | set(spent):
			record = records.get(name) or {}
			row = self._row(by_campaign.get(name, []), spent.get(name) if spend is not None else None)
			rows.append(
				{
					"campaign": name,
					"channel": record.get("channel"),
					"budget": record.get("budget"),
					"target_leads": record.get("target_leads"),
					"target_mqls": record.get("target_mqls"),
					"target_cpl": record.get("target_cpl"),
					**row,
				}
			)
		return sorted(rows, key=lambda r: (r["campaign"] == NO_CAMPAIGN, -r["leads"], r["campaign"]))

	def _platforms(self, leads, spend):
		if spend is None:
			return None
		by_source = group_by(leads, lambda lead: lead.source)
		rows = []
		for platform, items in group_by(spend, lambda r: r.platform or "Other").items():
			impressions = sum(r.impressions or 0 for r in items)
			clicks = sum(r.clicks or 0 for r in items)
			cost = sum(r.spend or 0 for r in items)
			rows.append(
				{
					"platform": platform,
					"impressions": impressions,
					"clicks": clicks,
					"ctr": ratio(clicks, impressions),
					"spend": money(cost),
					"cpc": cost_per(cost, clicks),
					"cpm": cost_per(cost * 1000, impressions),
					"platform_leads": sum(r.platform_leads or 0 for r in items),
					"crm_leads": len(by_source.get(_channel_of_platform(platform), [])),
				}
			)
		return sorted(rows, key=lambda r: -(r["impressions"] or 0))

	def _organic(self, leads):
		rows = self.reader.organic()
		if rows is None:
			return {"available": False, "rows": []}
		by_source = group_by(leads, lambda lead: lead.source)
		metrics = defaultdict(dict)
		for r in rows:
			name = (r.metric or "").strip().lower()
			if r.entity_type == TOTALS_BREAKDOWN.get(r.platform) and name not in NOT_ADDITIVE:
				metrics[r.platform][name] = r.value or 0
		search = metrics.get("Search Console")
		if search:
			search["ctr"] = ratio(search.get("clicks", 0), search.get("impressions", 0))
			search["position"] = self.reader.search_position(TOTALS_BREAKDOWN["Search Console"])
		result = []
		for platform, sources in ORGANIC_SOURCES.items():
			found = metrics.get(platform, {})
			headline = HEADLINE_METRICS.get(platform)
			result.append(
				{
					"platform": platform,
					"headline_metric": headline,
					"headline": found.get(headline) if headline else None,
					"metrics": found,
					"details": " · ".join(
						f"{label} {template.format(found[key])}"
						for key, label, template in DETAIL_METRICS.get(platform, [])
						if found.get(key) is not None
					),
					"leads": sum(len(by_source.get(source, [])) for source in sources),
				}
			)
		return {"available": True, "rows": result}

	def _offers(self, leads):
		rows = []
		for offer, group in group_by(leads, lambda lead: lead.offer or NO_OFFER).items():
			row = self._row(group, None)
			rows.append({"offer": offer, **strip_money(row, MONEY_KEYS)})
		return sorted(rows, key=lambda r: (r["offer"] == NO_OFFER, -r["leads"]))

	def _won_leads(self, leads):
		won_statuses = {s.name for s in self.reader.deal_statuses() if s.type == "Won"}
		deals = self.reader.deals_of_leads([lead.name for lead in leads], ["status"])
		return {d.lead for d in deals if d.status in won_statuses}

	def _total(self, spend):
		return None if spend is None else sum(r.spend or 0 for r in spend)


def paid_spend(scope, reader, notes):
	"""Ad spend rows in scope, each with the lead source it paid for, or None
	when spend cannot be shown for this view."""
	if scope.owner:
		notes.append("Ad spend has no owner, so spend and cost per lead are hidden while filtering by owner.")
		return None
	rows = reader.ad_spend()
	if rows is None:
		notes.append("No ad spend yet: spend, CPL and platform metrics appear once Ad Spend Daily is installed and readable.")
		return None
	if not rows:
		notes.append("No ad spend recorded in this date range.")
	campaigns = reader.campaigns({r.campaign for r in rows} - {None})
	allowed = scope.sources()
	for r in rows:
		r.channel = (campaigns.get(r.campaign) or {}).get("channel") or _channel_of_platform(r.platform)
	return [r for r in rows if allowed is None or r.channel in allowed]


def _channel_of_platform(platform):
	return PLATFORM_CHANNELS.get(platform, platform)


def _sum_by(rows, field, blank=None):
	totals = defaultdict(float)
	for row in rows or []:
		totals[row.get(field) or blank] += row.spend or 0
	return totals
