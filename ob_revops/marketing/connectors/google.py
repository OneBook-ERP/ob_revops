"""Google: Ads (spend, lead form webhook, offline conversions), GA4, Search Console
and YouTube Analytics. One OAuth client and refresh token per integration record.

API shapes: Google Ads API v25 (googleAds:searchStream with GAQL,
customers/{id}:uploadClickConversions), GA4 Data API v1beta runReport, Search
Console searchanalytics.query, YouTube Analytics v2 reports.query.
"""

import hmac
from datetime import datetime
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from ob_revops.marketing import http, oauth, organic, spend
from ob_revops.marketing.connectors import digits, require, secret
from ob_revops.marketing.http import PlatformError

ADS_VERSION = "v25"
ADS_BASE = f"https://googleads.googleapis.com/{ADS_VERSION}"


def access_token(integration):
	"""From the person who pressed Connect (marketing.oauth); Frappe refreshes it."""
	return oauth.token(integration)


# --- Ads spend -----------------------------------------------------------------

SPEND_QUERY = """
SELECT segments.date, customer.currency_code, campaign.id, campaign.name,
  campaign.advertising_channel_type, ad_group.id, ad_group.name,
  metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions
FROM ad_group
WHERE segments.date BETWEEN '{start}' AND '{end}'
"""


def ads_headers(integration):
	headers = {
		"Authorization": f"Bearer {access_token(integration)}",
		"developer-token": secret(integration, "developer_token"),
		"Content-Type": "application/json",
	}
	if integration.get("login_customer_id"):
		headers["login-customer-id"] = digits(integration.login_customer_id)
	return headers


def sync_ads_spend(integration, start, end):
	customer = digits(require(integration, "account_id"))
	batches = http.request(
		"POST",
		f"{ADS_BASE}/customers/{customer}/googleAds:searchStream",
		json={"query": SPEND_QUERY.format(start=start, end=end)},
		headers=ads_headers(integration),
	)
	count = 0
	# searchStream answers with a list of batches, each with its own results.
	for batch in batches if isinstance(batches, list) else [batches]:
		for result in batch.get("results", []):
			campaign = result.get("campaign", {})
			metrics = result.get("metrics", {})
			video = campaign.get("advertisingChannelType") == "VIDEO"
			spend.upsert_spend(
				{
					"date": result["segments"]["date"],
					"platform": "YouTube Ads" if video else "Google Ads",
					"account_id": customer,
					"platform_campaign_id": cstr(campaign.get("id")),
					"platform_campaign_name": campaign.get("name"),
					"ad_group": result.get("adGroup", {}).get("name"),
					"impressions": cint(metrics.get("impressions")),
					"clicks": cint(metrics.get("clicks")),
					# int64 fields arrive as strings; cost is in millionths.
					"spend": flt(metrics.get("costMicros")) / 1_000_000,
					"currency": result.get("customer", {}).get("currencyCode"),
					"platform_leads": round(flt(metrics.get("conversions"))),
				}
			)
			count += 1
	return count


# --- Ads lead form webhook ---------------------------------------------------

LEAD_FORM_COLUMNS = {
	"FULL_NAME": "full_name",
	"FIRST_NAME": "first_name",
	"LAST_NAME": "last_name",
	"EMAIL": "email",
	"WORK_EMAIL": "email",
	"PHONE_NUMBER": "mobile_no",
	"WORK_PHONE": "mobile_no",
	"COMPANY_NAME": "organization",
	"JOB_TITLE": "job_title",
}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def lead_form_webhook(**payload):
	"""Google Ads lead form assets post each lead here (webhook integration). The
	google_key Google sends must match the integration's Webhook Key."""
	payload.pop("cmd", None)
	return receive_lead_form(payload)


def receive_lead_form(payload):
	from ob_revops.marketing.capture import create_inbound_lead

	integration = frappe.get_doc("RevOps Integration", "Google Ads") if frappe.db.exists("RevOps Integration", "Google Ads") else None
	expected = secret(integration, "webhook_key", required=False) if integration else None
	if not expected or not hmac.compare_digest(cstr(payload.get("google_key")), expected):
		frappe.throw(_("Unknown webhook key."), frappe.AuthenticationError)
	if payload.get("is_test"):
		return {"lead": None, "test": True}
	lead_id = cstr(payload.get("lead_id"))
	existing = frappe.db.get_value("CRM Lead", {"platform_lead_id": f"google:{lead_id}"})
	if existing:
		return {"lead": existing, "existing": True}
	person = {}
	for column in payload.get("user_column_data") or []:
		field = LEAD_FORM_COLUMNS.get(column.get("column_id"))
		if field and column.get("string_value"):
			person.setdefault(field, column["string_value"].strip())
	full = person.pop("full_name", None)
	if full and not person.get("first_name"):
		first, _sep, last = full.partition(" ")
		person.update({"first_name": first, "last_name": last or None})
	person["first_name"] = person.get("first_name") or "Google lead"
	campaign = spend.resolve_campaign("Google Ads", cstr(payload.get("campaign_id")), None)
	return create_inbound_lead(
		person,
		last_touch={"utm_source": "google", "utm_medium": "lead_form", "gclid": cstr(payload.get("gcl_id"))},
		source="Google Ads",
		campaign=campaign,
		extra={"platform_lead_id": f"google:{lead_id}"},
	)


# --- offline conversions -----------------------------------------------------


def upload_conversion(integration, event, action, identity):
	"""Click conversion upload: gclid when we have it, hashed email/phone as well
	(Enhanced Conversions for Leads matches on those when the gclid is missing)."""
	customer = digits(require(integration, "account_id"))
	conversion = {
		"conversionAction": action if action.startswith("customers/") else f"customers/{customer}/conversionActions/{digits(action)}",
		"conversionDateTime": event.happened_at.strftime("%Y-%m-%d %H:%M:%S") + _offset(),
		"conversionValue": flt(event.value),
		"currencyCode": "INR",
		# conversions.send stops anyone without consent; personalisation was never asked.
		"consent": {"adUserData": "GRANTED", "adPersonalization": "DENIED"},
		"userIdentifiers": [{"hashedEmail": h} for h in identity["emails"]] + [{"hashedPhoneNumber": h} for h in identity["phones"]],
	}
	if identity.get("gclid"):
		conversion["gclid"] = identity["gclid"]
	response = http.request(
		"POST",
		f"{ADS_BASE}/customers/{customer}:uploadClickConversions",
		json={"conversions": [conversion], "partialFailure": True, "validateOnly": bool(cint(integration.get("test_mode")))},
		headers=ads_headers(integration),
	)
	if response.get("partialFailureError"):
		raise PlatformError(response["partialFailureError"].get("message") or cstr(response["partialFailureError"]))
	return response


def _offset():
	from zoneinfo import ZoneInfo

	offset = datetime.now(ZoneInfo(frappe.utils.get_system_timezone())).strftime("%z")
	return f"{offset[:3]}:{offset[3:]}"


# --- GA4 -----------------------------------------------------------------------

GA4_REPORTS = (("channel_group", "sessionDefaultChannelGroup"), ("landing_page", "landingPage"))
GA4_METRICS = ("sessions", "totalUsers", "engagedSessions", "keyEvents")


def sync_ga4(integration, start, end):
	property_id = digits(require(integration, "property_id"))
	headers = {"Authorization": f"Bearer {access_token(integration)}"}
	count = 0
	for entity_type, dimension in GA4_REPORTS:
		response = http.request(
			"POST",
			f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport",
			json={
				"dateRanges": [{"startDate": str(start), "endDate": str(end)}],
				"dimensions": [{"name": "date"}, {"name": dimension}],
				"metrics": [{"name": metric} for metric in GA4_METRICS],
				"limit": 10000,
			},
			headers=headers,
		)
		metric_names = [header["name"] for header in response.get("metricHeaders", [])]
		rows = []
		for row in response.get("rows", []):
			date_value, entity = (value["value"] for value in row["dimensionValues"])
			values = {name: flt(value["value"]) for name, value in zip(metric_names, row["metricValues"])}
			rows.append((datetime.strptime(date_value, "%Y%m%d").date(), entity_type, entity, values))
		count += organic.upsert_many("GA4", rows)
	return count


# --- Search Console -----------------------------------------------------------


# The API's largest page; a 90-day backfill by date and page easily passes 1,000 rows.
SEARCH_CONSOLE_PAGE = 25000


def sync_search_console(integration, start, end):
	site = require(integration, "property_id")
	headers = {"Authorization": f"Bearer {access_token(integration)}"}
	count = 0
	for dimension in ("query", "page"):
		rows = [
			(row["keys"][0], dimension, row["keys"][1], {m: row.get(m, 0) for m in ("clicks", "impressions", "ctr", "position")})
			for row in _search_console_rows(site, start, end, dimension, headers)
		]
		count += organic.upsert_many("Search Console", rows)
	return count


def _search_console_rows(site, start, end, dimension, headers):
	"""Every row, page by page: a capped request silently drops the rest."""
	rows, start_row = [], 0
	while True:
		response = http.request(
			"POST",
			f"https://www.googleapis.com/webmasters/v3/sites/{quote(site, safe='')}/searchAnalytics/query",
			json={
				"startDate": str(start),
				"endDate": str(end),
				"dimensions": ["date", dimension],
				"rowLimit": SEARCH_CONSOLE_PAGE,
				"startRow": start_row,
				"type": "web",
			},
			headers=headers,
		)
		batch = response.get("rows", [])
		rows += batch
		if len(batch) < SEARCH_CONSOLE_PAGE:
			return rows
		start_row += SEARCH_CONSOLE_PAGE


# --- YouTube Analytics --------------------------------------------------------

YOUTUBE_METRICS = "views,estimatedMinutesWatched,subscribersGained,likes"


def sync_youtube(integration, start, end):
	channel = (integration.get("property_id") or "").strip()
	response = http.request(
		"GET",
		"https://youtubeanalytics.googleapis.com/v2/reports",
		params={
			"ids": f"channel=={channel or 'MINE'}",
			"startDate": str(start),
			"endDate": str(end),
			"metrics": YOUTUBE_METRICS,
			"dimensions": "day",
		},
		headers={"Authorization": f"Bearer {access_token(integration)}"},
	)
	names = [header["name"] for header in response.get("columnHeaders", [])]
	rows = []
	for values in response.get("rows", []):
		record = dict(zip(names, values))
		day = record.pop("day")
		rows.append((day, "channel", channel or "MINE", record))
	return organic.upsert_many("YouTube", rows)
