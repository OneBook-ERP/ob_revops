"""Ad spend: one Ad Spend Daily row per day per ad, from platform CSV exports or the
API connectors, always with an INR figure next to the billed one.

A missing exchange rate is an error, never a zero: a zero would make CPL look
free on exactly the accounts (Meta, LinkedIn, billed in USD/EUR) we most need it.
"""

import csv
import io
import re
from datetime import datetime

import frappe
from frappe import _
from frappe.utils import cstr, flt, getdate

from ob_revops.marketing import touch as touch_rules

BASE_CURRENCY = "INR"
KEY_FIELDS = ("date", "platform", "platform_campaign_id", "ad_group", "ad")
VALUE_FIELDS = ("account_id", "campaign", "platform_campaign_name", "impressions", "clicks", "spend", "currency", "platform_leads")


class MissingRate(frappe.ValidationError):
	pass


def to_inr(amount, currency, date):
	"""`amount` in `currency` as INR, at the latest Currency Exchange rate on or before `date`."""
	currency = currency or BASE_CURRENCY
	if currency == BASE_CURRENCY or not flt(amount):
		return flt(amount)
	rate = _rate(currency, BASE_CURRENCY, date)
	if rate:
		return flt(amount) * rate
	inverse = _rate(BASE_CURRENCY, currency, date)
	if inverse:
		return flt(amount) / inverse
	raise MissingRate(
		_("No {0} to INR rate on or before {1}. Add it under Currency Exchange.").format(currency, date)
	)


def _rate(from_currency, to_currency, date):
	return flt(
		frappe.db.get_value(
			"Currency Exchange",
			{"from_currency": from_currency, "to_currency": to_currency, "date": ["<=", getdate(date)]},
			"exchange_rate",
			order_by="date desc",
		)
	)


def upsert_spend(values, via="API"):
	"""Create or update the row for (date, platform, campaign id, ad group, ad)."""
	values = dict(values)
	for field in KEY_FIELDS:
		values[field] = cstr(values.get(field)).strip()
	values["platform_campaign_id"] = values["platform_campaign_id"] or cstr(values.get("platform_campaign_name")).strip()
	existing = frappe.db.get_value("Ad Spend Daily", {field: values[field] for field in KEY_FIELDS})
	doc = frappe.get_doc("Ad Spend Daily", existing) if existing else frappe.new_doc("Ad Spend Daily")
	for field in (*KEY_FIELDS, *VALUE_FIELDS):
		if field in values and values[field] is not None:
			doc.set(field, values[field])
	doc.imported_via = via
	doc.save(ignore_permissions=True)
	return doc.name


def resolve_campaign(platform, platform_campaign_id, platform_campaign_name):
	"""The CRM campaign a platform campaign belongs to: whatever an earlier row was
	linked to (so a hand-made link sticks), else a UTM Campaign of the same name or slug."""
	if platform_campaign_id:
		linked = frappe.db.get_value(
			"Ad Spend Daily",
			{"platform": platform, "platform_campaign_id": platform_campaign_id, "campaign": ["is", "set"]},
			"campaign",
			order_by="date desc",
		)
		if linked:
			return linked
	return touch_rules.resolve_campaign(platform_campaign_name)


# --- CSV exports -------------------------------------------------------------

# Headers each platform's own export uses, per Ad Spend Daily field. A header
# ending in "*" matches as a prefix ("Amount spent (USD)").
CSV_MAPPINGS = {
	"Google Ads": {
		"date": ["Day", "Date"],
		"account_id": ["Customer ID", "Account ID"],
		"platform_campaign_name": ["Campaign"],
		"platform_campaign_id": ["Campaign ID"],
		"ad_group": ["Ad group"],
		"ad": ["Ad", "Ad ID"],
		"impressions": ["Impr.", "Impressions"],
		"clicks": ["Clicks"],
		"spend": ["Cost*"],
		"currency": ["Currency code", "Currency"],
		"platform_leads": ["Conversions", "Leads"],
	},
	"Meta Ads": {
		"date": ["Day", "Reporting starts"],
		"account_id": ["Account ID"],
		"platform_campaign_name": ["Campaign name"],
		"platform_campaign_id": ["Campaign ID"],
		"ad_group": ["Ad set name"],
		"ad": ["Ad name"],
		"impressions": ["Impressions"],
		"clicks": ["Link clicks", "Clicks (all)"],
		"spend": ["Amount spent*"],
		"currency": ["Currency"],
		"platform_leads": ["Leads", "On-Facebook leads", "Meta leads"],
	},
	"LinkedIn Ads": {
		"date": ["Start Date (in UTC)", "Start Date", "Date"],
		"account_id": ["Account ID"],
		"platform_campaign_name": ["Campaign Name"],
		"platform_campaign_id": ["Campaign ID"],
		"ad_group": ["Campaign Group Name"],
		"ad": ["Ad Name", "Creative Name"],
		"impressions": ["Impressions"],
		"clicks": ["Clicks"],
		"spend": ["Total Spent*", "Amount Spent*"],
		"currency": ["Currency"],
		"platform_leads": ["Leads"],
	},
}
CSV_MAPPINGS["YouTube Ads"] = CSV_MAPPINGS["Google Ads"]
CSV_MAPPINGS["Other"] = {
	"date": ["Date", "Day"],
	"platform_campaign_name": ["Campaign"],
	"platform_campaign_id": ["Campaign ID"],
	"ad_group": ["Ad group", "Ad set"],
	"ad": ["Ad"],
	"impressions": ["Impressions"],
	"clicks": ["Clicks"],
	"spend": ["Spend*", "Cost*", "Amount*"],
	"currency": ["Currency"],
	"platform_leads": ["Leads"],
}
# LinkedIn exports US dates; the others follow the account locale, Indian here.
DATE_FORMATS = {
	"LinkedIn Ads": ("%Y-%m-%d", "%m/%d/%Y", "%b %d, %Y", "%d/%m/%Y"),
	"default": ("%Y-%m-%d", "%d/%m/%Y", "%b %d, %Y", "%d %b %Y", "%d-%m-%Y", "%m/%d/%Y"),
}
INT_FIELDS = ("impressions", "clicks", "platform_leads")


@frappe.whitelist(methods=["POST"])
def import_spend_csv(csv_text, platform):
	"""Import a platform's own export. Returns counts and the rows that failed, so
	one row without an exchange rate doesn't lose the whole file."""
	frappe.has_permission("Ad Spend Daily", "create", throw=True)
	if platform not in CSV_MAPPINGS:
		frappe.throw(_("Unknown platform {0}.").format(platform))
	header, records = _locate_table(cstr(csv_text).lstrip("﻿"), CSV_MAPPINGS[platform])
	columns, header_currency = _columns(header, CSV_MAPPINGS[platform])
	result = {"imported": 0, "skipped": 0, "errors": []}
	for line, record in records:
		values = {field: record[index].strip() for field, index in columns.items() if index < len(record)}
		if not _is_data_row(values):
			result["skipped"] += 1
			continue
		try:
			row = _row_values(values, platform, header_currency)
			frappe.db.savepoint("spend_row")
			upsert_spend(row, via="CSV")
			result["imported"] += 1
		except Exception as error:
			frappe.db.rollback(save_point="spend_row")
			result["errors"].append({"row": line, "error": cstr(error) or error.__class__.__name__})
	return result


def _locate_table(text, mapping):
	"""Exports put report titles above the header; the header is the first row that
	has the date column."""
	rows = list(csv.reader(io.StringIO(text)))
	for index, row in enumerate(rows):
		if any(_matches(cell, candidate) for cell in row for candidate in mapping["date"]):
			return row, [(index + offset + 2, record) for offset, record in enumerate(rows[index + 1 :]) if any(c.strip() for c in record)]
	frappe.throw(_("Couldn't find the header row: expected a column named {0}.").format(" or ".join(mapping["date"])))


def _columns(header, mapping):
	columns, currency = {}, None
	for field, candidates in mapping.items():
		for candidate in candidates:
			index = next((i for i, cell in enumerate(header) if _matches(cell, candidate)), None)
			if index is not None:
				columns[field] = index
				if field == "spend":
					found = re.search(r"\(([A-Z]{3})\)", header[index])
					currency = found.group(1) if found else None
				break
	if "spend" not in columns:
		frappe.throw(_("Couldn't find the spend column."))
	return columns, currency


def _matches(cell, candidate):
	cell = cell.strip().lower()
	candidate = candidate.lower()
	return cell.startswith(candidate[:-1]) if candidate.endswith("*") else cell == candidate


def _is_data_row(values):
	date = values.get("date", "")
	return bool(date) and not date.lower().startswith("total") and date not in ("--", "-")


def _row_values(values, platform, header_currency):
	row = {"platform": platform, "date": _parse_date(values["date"], platform)}
	for field in ("account_id", "platform_campaign_name", "platform_campaign_id", "ad_group", "ad"):
		row[field] = values.get(field, "")
	for field in INT_FIELDS:
		row[field] = int(_number(values.get(field)))
	row["spend"] = _number(values.get("spend"))
	row["currency"] = (values.get("currency") or header_currency or BASE_CURRENCY).upper()
	return row


def _number(text):
	text = re.sub(r"[^0-9.\-]", "", cstr(text))
	return flt(text) if text not in ("", "-", ".") else 0.0


def _parse_date(text, platform):
	for fmt in DATE_FORMATS.get(platform, DATE_FORMATS["default"]):
		try:
			return datetime.strptime(text.strip(), fmt).date()
		except ValueError:
			continue
	frappe.throw(_("Couldn't read the date {0}.").format(text))
