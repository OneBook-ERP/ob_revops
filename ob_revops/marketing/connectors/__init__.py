"""Platform connectors. Each sync function takes (integration, start, end) and returns
the number of rows it wrote; sync.run wraps it in a RevOps Sync Log."""

from datetime import timedelta

import frappe
from frappe.utils import getdate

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
