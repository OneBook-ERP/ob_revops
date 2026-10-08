"""Data rules on CRM Lead and CRM Deal, wired through doc_events.

The rules guard what people type. Leads that arrive on their own — Facebook sync,
a web form, a background import — are never refused: a lead lost to a validation
error costs more than a lead filed as Unattributed.
"""

import frappe
from frappe import _
from frappe.utils import add_days, flt, now_datetime, today

from ob_revops.defaults import EMPLOYEE_BANDS, SOURCE_ALIASES

MQL_FITS = ("A - Ideal", "B - Good")
MQL_INTENTS = ("Warm", "Hot")


def lead_before_validate(doc, method=None):
	normalise_source(doc)


def lead_validate(doc, method=None):
	settings = frappe.get_cached_doc("FCRM Settings")
	check_source(doc, settings, require_offer=True)
	suggest_icp_fit(doc, settings)
	fill_intent_from_offer(doc)
	check_icp_fit_to_qualify(doc, settings)
	default_follow_up(doc, "CRM Lead Status", "revisit_on", settings.get("nurture_revisit_days"))
	mark_mql(doc)


def deal_before_validate(doc, method=None):
	normalise_source(doc)


def deal_validate(doc, method=None):
	settings = frappe.get_cached_doc("FCRM Settings")
	# A converted deal inherits its lead's source; the lead was the gate.
	if not doc.get("lead"):
		check_source(doc, settings, require_offer=False)
	suggest_icp_fit(doc, settings)
	default_follow_up(doc, "CRM Deal Status", "follow_up_on", settings.get("stalled_follow_up_days"))
	split_deal_value(doc)


def normalise_source(doc):
	"""CRM's own syncs write source names of their own; file them under the model's."""
	alias = SOURCE_ALIASES.get(doc.get("source"))
	if not alias:
		return
	channel, offer = alias
	doc.source = channel
	if not doc.get("offer"):
		doc.offer = offer


def check_source(doc, settings, require_offer):
	if not (doc.is_new() or doc.has_value_changed("source")):
		return
	if not is_interactive():
		if not doc.get("source"):
			doc.source = "Unattributed"
		return
	if settings.get("require_source") and not doc.get("source"):
		frappe.throw(_("Pick a source: the channel this {0} came from.").format(_(doc.doctype)))
	if (
		require_offer
		and settings.get("require_offer_for_inbound")
		and not doc.get("offer")
		and is_inbound(doc.get("source"))
	):
		frappe.throw(_("Pick an offer: which call-to-action did this inbound lead take?"))


def is_interactive():
	"""A signed-in person saving through a request, as opposed to a sync, a web form
	or a background job."""
	return (
		bool(getattr(frappe.local, "request", None))
		and frappe.session.user != "Guest"
		and not frappe.flags.in_import
	)


def is_inbound(source):
	if not source:
		return False
	group = frappe.get_cached_value("CRM Lead Source", source, "channel_group") or ""
	return group.startswith("Inbound")


def suggest_icp_fit(doc, settings):
	if doc.get("icp_fit") or not settings.get("suggest_icp_fit"):
		return
	for rule in settings.get("icp_rules") or []:
		if rule_matches(rule, doc):
			doc.icp_fit = rule.icp_fit
			return


def rule_matches(rule, doc):
	"""Every condition the rule fills in must hold; empty conditions match anything."""
	if rule.industry and rule.industry != doc.get("industry"):
		return False
	if rule.territory and rule.territory != doc.get("territory"):
		return False
	if rule.employees_from or rule.employees_to:
		band = doc.get("no_of_employees")
		if band not in EMPLOYEE_BANDS:
			return False
		low = EMPLOYEE_BANDS.index(rule.employees_from) if rule.employees_from else 0
		high = EMPLOYEE_BANDS.index(rule.employees_to) if rule.employees_to else len(EMPLOYEE_BANDS) - 1
		if not low <= EMPLOYEE_BANDS.index(band) <= high:
			return False
	if flt(rule.min_annual_revenue) and flt(doc.get("annual_revenue")) < flt(rule.min_annual_revenue):
		return False
	return True


def fill_intent_from_offer(doc):
	if doc.get("lead_temperature") or not doc.get("offer"):
		return
	intent = frappe.get_cached_value("Lead Offer", doc.offer, "intent")
	if intent:
		doc.lead_temperature = intent


def check_icp_fit_to_qualify(doc, settings):
	# CRM marks converted leads Qualified with db_set, which skips validation, so
	# this only catches a person setting the status by hand.
	if not settings.get("require_icp_fit_to_qualify") or doc.get("icp_fit"):
		return
	if doc.has_value_changed("status") and status_type("CRM Lead Status", doc.status) == "Won":
		frappe.throw(_("Set the ICP fit before marking this lead {0}.").format(_(doc.status)))


def default_follow_up(doc, status_doctype, fieldname, days):
	"""Parking a record (an On Hold status) needs a date to come back to it."""
	if doc.get(fieldname) or not doc.has_value_changed("status"):
		return
	if status_type(status_doctype, doc.status) == "On Hold":
		doc.set(fieldname, add_days(today(), days or 30))


def mark_mql(doc):
	"""MQL is a moment, not a state: stamped once, never cleared."""
	if doc.get("mql"):
		return
	if status_type("CRM Lead Status", doc.status) == "Lost":
		return
	if doc.get("icp_fit") in MQL_FITS and doc.get("lead_temperature") in MQL_INTENTS:
		doc.mql = 1
		doc.mql_on = now_datetime()


def split_deal_value(doc):
	fee, mrr, amc = (flt(doc.get(f)) for f in ("implementation_fee", "hosting_mrr", "support_amc"))
	if not (fee or mrr or amc):
		return
	first_year = fee + 12 * mrr + amc
	doc.deal_value = first_year
	if not flt(doc.get("expected_deal_value")):
		doc.expected_deal_value = first_year


def status_type(doctype, status):
	return frappe.get_cached_value(doctype, status, "type") if status else None
