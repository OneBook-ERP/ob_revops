"""Platform connectors. Each sync function takes (integration, start, end) and returns
the number of rows it wrote; sync.run wraps it in a RevOps Sync Log."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import get_datetime, get_system_timezone, getdate

from ob_revops.marketing.http import PlatformError


def secret(integration, fieldname, required=True):
	value = integration.get_password(fieldname, raise_exception=False) if integration.get(fieldname) else None
	if required and not value:
		raise PlatformError(f"{integration.platform}: set {integration.meta.get_label(fieldname)} on the integration first.")
	return value


def require(integration, fieldname):
	value = (integration.get(fieldname) or "").strip()
	if not value:
		raise PlatformError(f"{integration.platform}: set {integration.meta.get_label(fieldname)} on the integration first.")
	return value


def days(start, end):
	day, end = getdate(start), getdate(end)
	while day <= end:
		yield day
		day += timedelta(days=1)


def digits(value):
	return "".join(ch for ch in (value or "") if ch.isdigit())


def epoch_seconds(value):
	"""A stored datetime, naive in the site's time zone, as Unix seconds. Not
	`datetime.timestamp()`, which reads it in the server's zone: on a UTC server an
	India site's events landed 5.5 hours in the future."""
	return get_datetime(value).replace(tzinfo=ZoneInfo(get_system_timezone())).timestamp()
