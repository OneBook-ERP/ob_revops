"""Qualify: why a lead is, or isn't, an MQL.

The rule itself lives in rules.mark_mql (fit A/B, intent Warm/Hot, not
Disqualified); this only explains it, check by check, with the data that is
missing for the checks that can't pass yet.
"""

import frappe
from frappe import _

from ob_revops.rules import MQL_FITS, MQL_INTENTS, status_type

# What the ICP rules read (rules.rule_matches) and what sets intent (the offer).
FIT_INPUTS = ("industry", "no_of_employees", "territory", "annual_revenue")
INTENT_INPUTS = ("offer",)


@frappe.whitelist()
def explain_mql(lead):
	doc = frappe.get_doc("CRM Lead", lead)
	doc.check_permission("read")
	checks = [_fit_check(doc), _intent_check(doc), _stage_check(doc)]
	missing = _missing(doc, checks)
	return {
		"lead": doc.name,
		"mql": bool(doc.get("mql")),
		"mql_on": doc.get("mql_on"),
		"checks": checks,
		"missing": missing,
		"verdict": _verdict(doc, checks),
		"handoff": {
			"sla": doc.get("handoff_sla"),
			"due_on": doc.get("handoff_due_on"),
			"handed_off_on": doc.get("handed_off_on"),
			"contacted_on": doc.get("handoff_contacted_on"),
			"owner": doc.get("lead_owner"),
		},
	}


def _fit_check(doc):
	fit = doc.get("icp_fit")
	return {
		"key": "fit",
		"label": _("ICP fit is A or B"),
		"value": fit or None,
		"ok": fit in MQL_FITS,
		"detail": _("Not set yet") if not fit else (_("Fit {0}").format(fit)),
	}


def _intent_check(doc):
	intent = doc.get("lead_temperature")
	return {
		"key": "intent",
		"label": _("Intent is Warm or Hot"),
		"value": intent or None,
		"ok": intent in MQL_INTENTS,
		"detail": _("Not set yet") if not intent else _("Intent {0}").format(intent),
	}


def _stage_check(doc):
	lost = status_type("CRM Lead Status", doc.status) == "Lost"
	return {
		"key": "stage",
		"label": _("Not disqualified"),
		"value": doc.status,
		"ok": not lost,
		"detail": _("Disqualified: {0}").format(doc.get("lost_reason") or _("no reason")) if lost else doc.status,
	}


def _missing(doc, checks):
	failing = {c["key"] for c in checks if not c["ok"] and not c["value"]}
	inputs = (FIT_INPUTS if "fit" in failing else ()) + (INTENT_INPUTS if "intent" in failing else ())
	meta = frappe.get_meta("CRM Lead")
	return [
		{"fieldname": field, "label": _(meta.get_label(field))}
		for field in inputs
		if meta.has_field(field) and not doc.get(field)
	]


def _verdict(doc, checks):
	if doc.get("mql"):
		return _("MQL since {0}").format(frappe.utils.format_datetime(doc.mql_on)) if doc.get("mql_on") else _("MQL")
	failing = [c["label"] for c in checks if not c["ok"]]
	return _("Not an MQL yet: needs {0}").format(", ".join(failing).lower()) if failing else _("Becomes MQL on next save")
