"""Meta: Marketing API Insights (spend), Conversions API for CRM, Instagram insights.

Meta lead ads themselves come in through CRM's own Facebook lead sync (configured
in CRM's settings); capture.fill_from_lead_form maps them onto our campaigns.
"""

from datetime import datetime, time, timedelta

import frappe
from frappe.utils import cint, cstr, flt

from ob_revops.marketing import http, organic, spend
from ob_revops.marketing.connectors import days, digits, epoch_seconds, require, secret
from ob_revops.marketing.http import PlatformError

GRAPH = "https://graph.facebook.com"
DEFAULT_VERSION = "v23.0"
INSIGHT_FIELDS = "campaign_id,campaign_name,adset_name,ad_id,ad_name,impressions,inline_link_clicks,spend,actions,account_currency,date_start"
# "lead" already sums Meta's lead types; the others are fallbacks when it is absent.
LEAD_ACTIONS = ("lead", "onsite_conversion.lead_grouped", "offsite_conversion.fb_pixel_lead")
INSTAGRAM_METRICS = "views,reach,profile_views,website_clicks,accounts_engaged"


def graph_url(integration, path):
	return f"{GRAPH}/{(integration.get('api_version') or DEFAULT_VERSION).strip()}/{path.lstrip('/')}"


def sync_insights(integration, start, end):
	account = digits(require(integration, "account_id"))
	url = graph_url(integration, f"act_{account}/insights")
	params = {
		"access_token": secret(integration, "access_token"),
		"level": "ad",
		"time_increment": 1,
		"time_range": frappe.as_json({"since": str(start), "until": str(end)}, indent=None),
		"fields": INSIGHT_FIELDS,
		"limit": 500,
	}
	count = 0
	while url:
		response = http.request("GET", url, params=params)
		for row in response.get("data", []):
			spend.upsert_spend(
				{
					"date": row["date_start"],
					"platform": "Meta Ads",
					"account_id": account,
					"platform_campaign_id": cstr(row.get("campaign_id")),
					"platform_campaign_name": row.get("campaign_name"),
					"ad_group": row.get("adset_name"),
					"ad": row.get("ad_name"),
					"impressions": cint(row.get("impressions")),
					"clicks": cint(row.get("inline_link_clicks")),
					"spend": flt(row.get("spend")),
					"currency": row.get("account_currency"),
					"platform_leads": _leads(row.get("actions")),
				}
			)
			count += 1
		# The next page URL already carries every parameter, the token included.
		url, params = (response.get("paging") or {}).get("next"), None
	return count


def _leads(actions):
	by_type = {action.get("action_type"): cint(flt(action.get("value"))) for action in actions or []}
	return next((by_type[kind] for kind in LEAD_ACTIONS if kind in by_type), 0)


def send_capi(integration, event, event_name, identity):
	"""Conversions API for CRM: the lead's stage change, matched on Meta's own lead id
	when the lead came from a Meta lead form, and on hashed email/phone otherwise."""
	dataset = require(integration, "property_id")
	user_data = {}
	if identity.get("meta_lead_id"):
		user_data["lead_id"] = cint(identity["meta_lead_id"]) or identity["meta_lead_id"]
	if identity["emails"]:
		user_data["em"] = identity["emails"]
	if identity["phones"]:
		user_data["ph"] = identity["phones"]
	for key in ("fbc", "fbp"):
		if identity.get(key):
			user_data[key] = identity[key]
	payload = {
		"data": [
			{
				"event_name": event_name,
				"event_time": int(epoch_seconds(event.happened_at)),
				"action_source": "system_generated",
				"event_id": event.name,
				"user_data": user_data,
				"custom_data": {"event_source": "crm", "lead_event_source": "OneBook CRM", "value": flt(event.value), "currency": "INR"},
			}
		]
	}
	if cint(integration.get("test_mode")):
		payload["test_event_code"] = require(integration, "test_event_code")
	response = http.request(
		"POST", graph_url(integration, f"{dataset}/events"), params={"access_token": secret(integration, "access_token")}, json=payload
	)
	if not cint(response.get("events_received")):
		raise PlatformError(f"Meta did not accept the event: {cstr(response)[:500]}")
	return response


def sync_instagram(integration, start, end):
	"""Instagram account insights, one call per day: `views` (which replaced
	impressions) only answers with metric_type=total_value, which sums the range."""
	user = require(integration, "property_id")
	token = secret(integration, "access_token")
	count = 0
	for day in days(start, end):
		since = datetime.combine(day, time.min)
		response = http.request(
			"GET",
			graph_url(integration, f"{user}/insights"),
			params={
				"metric": INSTAGRAM_METRICS,
				"period": "day",
				"metric_type": "total_value",
				"since": int(since.timestamp()),
				"until": int((since + timedelta(days=1)).timestamp()),
				"access_token": token,
			},
		)
		values = {item["name"]: flt((item.get("total_value") or {}).get("value")) for item in response.get("data", [])}
		count += organic.upsert_many("Instagram", [(day, "account", user, values)])
	return count
