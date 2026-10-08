"""LinkedIn versioned REST API (https://api.linkedin.com/rest, `LinkedIn-Version:
YYYYMM`): adAnalytics (spend), Lead Gen Forms, Conversions API, and organization
page statistics.

Rest.li query syntax (List(...), (start:(...))) is not form encoding, so these
URLs are built by hand with only the URNs percent-encoded.
"""

from datetime import datetime, time, timedelta
from urllib.parse import quote

import frappe
from frappe.utils import cint, cstr, flt, getdate

from ob_revops.marketing import http, organic, spend
from ob_revops.marketing.connectors import cached_token, digits, require, secret

BASE = "https://api.linkedin.com/rest"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
DEFAULT_VERSION = "202609"
PREDEFINED_FIELDS = {
	"FIRST_NAME": "first_name",
	"LAST_NAME": "last_name",
	"EMAIL": "email",
	"WORK_EMAIL": "email",
	"PHONE_NUMBER": "mobile_no",
	"WORK_PHONE": "mobile_no",
	"COMPANY_NAME": "organization",
	"JOB_TITLE": "job_title",
}


def access_token(integration):
	refresh_token = secret(integration, "refresh_token", required=False)
	if not refresh_token:
		return secret(integration, "access_token")

	def fetch():
		response = http.request(
			"POST",
			TOKEN_URL,
			data={
				"grant_type": "refresh_token",
				"refresh_token": refresh_token,
				"client_id": secret(integration, "client_id"),
				"client_secret": secret(integration, "client_secret"),
			},
		)
		return response["access_token"], response.get("expires_in")

	return cached_token(f"linkedin:{integration.name}", fetch)


def headers(integration):
	return {
		"Authorization": f"Bearer {access_token(integration)}",
		"LinkedIn-Version": (integration.get("api_version") or DEFAULT_VERSION).strip(),
		"X-Restli-Protocol-Version": "2.0.0",
	}


def _urn(kind, value):
	return quote(f"urn:li:{kind}:{digits(value)}", safe="")


def _date_range(start, end):
	s, e = getdate(start), getdate(end)
	return f"(start:(year:{s.year},month:{s.month},day:{s.day}),end:(year:{e.year},month:{e.month},day:{e.day}))"


def _ms(day):
	return int(datetime.combine(getdate(day), time.min).timestamp() * 1000)


# --- adAnalytics -------------------------------------------------------------


def sync_ad_analytics(integration, start, end):
	account = digits(require(integration, "account_id"))
	request_headers = headers(integration)
	currency = http.request("GET", f"{BASE}/adAccounts/{account}", headers=request_headers).get("currency")
	names = _campaign_names(account, request_headers)
	url = (
		f"{BASE}/adAnalytics?q=analytics&pivot=CAMPAIGN&timeGranularity=DAILY"
		f"&dateRange={_date_range(start, end)}&accounts=List({_urn('sponsoredAccount', account)})"
		"&fields=dateRange,pivotValues,impressions,clicks,costInLocalCurrency,oneClickLeads"
	)
	count = 0
	for element in http.request("GET", url, headers=request_headers).get("elements", []):
		campaign_id = cstr((element.get("pivotValues") or [""])[0]).rsplit(":", 1)[-1]
		start_day = element["dateRange"]["start"]
		spend.upsert_spend(
			{
				"date": f"{start_day['year']}-{start_day['month']:02d}-{start_day['day']:02d}",
				"platform": "LinkedIn Ads",
				"account_id": account,
				"platform_campaign_id": campaign_id,
				"platform_campaign_name": names.get(campaign_id),
				"impressions": cint(element.get("impressions")),
				"clicks": cint(element.get("clicks")),
				"spend": flt(element.get("costInLocalCurrency")),
				"currency": currency,
				"platform_leads": cint(element.get("oneClickLeads")),
			}
		)
		count += 1
	return count


def _campaign_names(account, request_headers):
	names, start = {}, 0
	while True:
		response = http.request(
			"GET", f"{BASE}/adAccounts/{account}/adCampaigns?q=search&start={start}&count=100", headers=request_headers
		)
		elements = response.get("elements", [])
		names.update({cstr(element["id"]): element.get("name") for element in elements})
		if len(elements) < 100:
			return names
		start += 100


# --- Lead Gen Forms ----------------------------------------------------------


def sync_lead_forms(integration, start, end):
	"""Sponsored lead form responses submitted in the window become leads; the
	response id stops a re-read creating them twice."""
	from ob_revops.marketing.capture import create_inbound_lead

	account = digits(require(integration, "account_id"))
	request_headers = headers(integration)
	until = _ms(getdate(end)) + 24 * 3600 * 1000
	url = (
		f"{BASE}/leadFormResponses?q=owner&owner=(sponsoredAccount:{_urn('sponsoredAccount', account)})"
		f"&leadType=(leadType:SPONSORED)&limitedToTestLeads=false"
		f"&submittedAtTimeRange=(start:{_ms(start)},end:{until})"
	)
	forms, count = {}, 0
	for element in http.request("GET", url, headers=request_headers).get("elements", []):
		platform_id = f"linkedin:{element['id']}"
		if frappe.db.exists("CRM Lead", {"platform_lead_id": platform_id}):
			continue
		form_id = _form_id(element.get("versionedLeadGenFormUrn"))
		if form_id not in forms:
			forms[form_id] = _form_questions(form_id, request_headers)
		person = _answers(element.get("formResponse") or {}, forms[form_id])
		if not person.get("first_name"):
			person["first_name"] = "LinkedIn lead"
		campaign_id = cstr(((element.get("leadMetadata") or {}).get("sponsoredLeadMetadata") or {}).get("campaign")).rsplit(":", 1)[-1]
		consented = any(c.get("accepted") for c in (element.get("formResponse") or {}).get("consentResponses") or [])
		create_inbound_lead(
			person,
			last_touch={"utm_source": "linkedin", "utm_medium": "lead_form"},
			source="LinkedIn Ads",
			campaign=spend.resolve_campaign("LinkedIn Ads", campaign_id, None),
			consent=(1 if consented else 0, "Consent ticked on the LinkedIn lead form." if consented else None),
			extra={"platform_lead_id": platform_id},
		)
		count += 1
	return count


def _form_id(versioned_urn):
	# urn:li:versionedLeadGenForm:(urn:li:leadGenForm:123,1) -> 123
	text = cstr(versioned_urn)
	marker = "leadGenForm:"
	return text[text.find(marker) + len(marker) :].split(",")[0].rstrip(")") if marker in text else text


def _form_questions(form_id, request_headers):
	form = http.request("GET", f"{BASE}/leadForms/{form_id}", headers=request_headers)
	questions = (form.get("content") or {}).get("questions") or []
	return {q["questionId"]: PREDEFINED_FIELDS.get(q.get("predefinedField")) for q in questions}


def _answers(form_response, questions):
	person = {}
	for answer in form_response.get("answers") or []:
		field = questions.get(answer.get("questionId"))
		value = ((answer.get("answerDetails") or {}).get("textQuestionAnswer") or {}).get("answer")
		if field and value:
			person.setdefault(field, value.strip())
	return person


# --- Conversions API ---------------------------------------------------------


def send_conversion(integration, event, rule, identity):
	user_ids = [{"idType": "SHA256_EMAIL", "idValue": h} for h in identity["emails"]]
	if identity.get("li_fat_id"):
		user_ids.append({"idType": "LINKEDIN_FIRST_PARTY_ADS_TRACKING_UUID", "idValue": identity["li_fat_id"]})
	payload = {
		"conversion": rule if rule.startswith("urn:") else f"urn:lla:llaPartnerConversion:{digits(rule)}",
		"conversionHappenedAt": int(event.happened_at.timestamp() * 1000),
		"conversionValue": {"currencyCode": "INR", "amount": f"{flt(event.value):.2f}"},
		"user": {"userIds": user_ids},
		"eventId": event.name,
	}
	return http.request("POST", f"{BASE}/conversionEvents", json=payload, headers=headers(integration))


# --- organization page -------------------------------------------------------


def sync_page(integration, start, end):
	organization = require(integration, "property_id")
	request_headers = headers(integration)
	urn = _urn("organization", organization)
	interval = f"(timeRange:(start:{_ms(start)},end:{_ms(getdate(end) + timedelta(days=1))}),timeGranularityType:DAY)"
	rows = []
	shares = http.request(
		"GET",
		f"{BASE}/organizationalEntityShareStatistics?q=organizationalEntity&organizationalEntity={urn}&timeIntervals={interval}",
		headers=request_headers,
	)
	for element in shares.get("elements", []):
		stats = element.get("totalShareStatistics") or {}
		values = {k: stats.get(k, 0) for k in ("impressionCount", "uniqueImpressionsCount", "clickCount", "likeCount", "commentCount", "shareCount", "engagement")}
		rows.append((_day(element), "organization", organization, values))
	followers = http.request(
		"GET",
		f"{BASE}/organizationalEntityFollowerStatistics?q=organizationalEntity&organizationalEntity={urn}&timeIntervals={interval}",
		headers=request_headers,
	)
	for element in followers.get("elements", []):
		gains = element.get("followerGains") or {}
		rows.append((_day(element), "organization", organization, {"organicFollowerGain": gains.get("organicFollowerGain", 0), "paidFollowerGain": gains.get("paidFollowerGain", 0)}))
	return organic.upsert_many("LinkedIn Page", rows)


def _day(element):
	return datetime.fromtimestamp(element["timeRange"]["start"] / 1000).date()
