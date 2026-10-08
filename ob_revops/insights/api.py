"""The Insights page's only endpoints."""

import frappe
from frappe import _
from frappe.utils import add_months, get_first_day, getdate, today

from ob_revops.defaults import CHANNEL_GROUPS
from ob_revops.insights.activity import Activity
from ob_revops.insights.data import Reader
from ob_revops.insights.economics import Economics
from ob_revops.insights.funnel import Funnel
from ob_revops.insights.marketing import Marketing
from ob_revops.insights.quality import Quality
from ob_revops.insights.sales import Sales
from ob_revops.insights.scope import Scope

TABS = {
	"marketing": Marketing,
	"funnel": Funnel,
	"sales": Sales,
	"economics": Economics,
	"activity": Activity,
	"quality": Quality,
}


@frappe.whitelist(methods=["GET"])
def get(tab, from_date=None, to_date=None, cohort=None, channel=None, channel_group=None, campaign=None, owner=None):
	"""One tab's numbers for the given filters."""
	_assert_reader()
	builder = TABS.get(tab)
	if not builder:
		frappe.throw(_("Unknown Insights tab: {0}").format(tab))
	scope = Scope(
		from_date=from_date,
		to_date=to_date,
		cohort=cohort,
		channel=channel,
		channel_group=channel_group,
		campaign=campaign,
		owner=owner,
	)
	return {"tab": tab, "scope": scope.as_dict(), "show_money": scope.show_money, **builder(scope).build()}


@frappe.whitelist(methods=["GET"])
def options():
	"""What the filter bar offers."""
	_assert_reader()
	scope = Scope()
	team = Reader(scope).team()
	return {
		"show_money": scope.show_money,
		"defaults": {"from_date": str(scope.start), "to_date": str(scope.end)},
		"channels": frappe.get_all("CRM Lead Source", fields=["name", "channel_group"], order_by="name asc"),
		"channel_groups": CHANNEL_GROUPS,
		"campaigns": frappe.get_all("UTM Campaign", pluck="name", order_by="name asc"),
		"owners": frappe.get_all(
			"User",
			filters={"name": ["in", team or [""]], "enabled": 1},
			fields=["name", "full_name"],
			order_by="full_name asc",
		),
		"months": _months(),
	}


def _assert_reader():
	if not frappe.has_permission("CRM Lead", "read"):
		frappe.throw(_("Insights needs read access to CRM leads."), frappe.PermissionError)


def _months():
	"""Lead-created months, newest first, for the cohort picker."""
	first = frappe.get_all("CRM Lead", fields=["creation"], order_by="creation asc", limit=1, pluck="creation")
	first = first[0] if first else None
	cursor, last = get_first_day(getdate(first or today())), get_first_day(getdate(today()))
	months = []
	while cursor <= last:
		months.append(cursor.strftime("%Y-%m"))
		cursor = add_months(cursor, 1)
	return months[::-1]
