"""Plan: the campaign brief, targets and budget pacing, and the daily campaign alerts.

Pacing compares spend to date (Ad Spend Daily) with the share of the budget the
days elapsed would justify: day 10 of a 30-day ₹30,000 campaign should have spent
₹10,000. Off by more than the tolerance in settings is over or under pace.
"""

import frappe
from frappe import _
from frappe.utils import date_diff, flt, fmt_money, getdate, today

from ob_revops.cycle import settings
from ob_revops.cycle.launch import launch_tasks
from ob_revops.cycle.measure import can_see_money, get_campaign_metrics
from ob_revops.cycle.notify import marketing_managers, notify_doc_user

PLAN_FIELDS = ("brief", "audience", "target_leads", "target_mqls", "target_cpl")
CAMPAIGN_FIELDS = (
	"name",
	"campaign_status",
	"campaign_owner",
	"offer",
	"channel",
	"landing_page",
	"start_date",
	"end_date",
	"budget",
	*PLAN_FIELDS,
)
PACING_MONEY_KEYS = ("budget", "spend", "expected_to_date", "projected")

# The first prompt; while it is still in the brief, the brief hasn't been written.
BRIEF_PROMPT = "What this campaign must achieve, and why now."
BRIEF_TEMPLATE = f"""
<h3>Brief</h3><p>{BRIEF_PROMPT}</p>
<h3>Audience</h3><p>Who we want: industry, size, role, region. Who we don't.</p>
<h3>Offer</h3><p>The call to action and what the lead gets for it.</p>
<h3>Channels</h3><p>Where it runs, with the budget split between them.</p>
<h3>Timeline</h3><p>Launch date, checkpoints, end date.</p>
""".strip()


def fill_brief_template(doc, method=None):
	if not doc.get("brief") and frappe.get_meta("UTM Campaign").has_field("brief"):
		doc.brief = BRIEF_TEMPLATE


@frappe.whitelist()
def get_campaign_plan(campaign):
	"""Everything the campaign-plan panel shows: plan fields, numbers vs targets,
	pacing, launch checklist and the alerts that apply now."""
	doc = frappe.get_doc("UTM Campaign", campaign)
	doc.check_permission("read")
	meta = frappe.get_meta("UTM Campaign")
	values = {field: doc.get(field) for field in CAMPAIGN_FIELDS if field == "name" or meta.has_field(field)}
	(metrics,) = get_campaign_metrics(campaigns=[campaign])
	pace = pacing(doc, metrics["spend"]) if can_see_money() else _without_money(pacing(doc, 0))
	tasks = launch_tasks(campaign)
	if not can_see_money():
		values.update(dict.fromkeys(("budget", "target_cpl")))
	return {
		"campaign": values,
		"metrics": metrics,
		"pacing": pace,
		"launch": {
			"tasks": tasks,
			"done": sum(1 for task in tasks if task.status in ("Completed", "Cancelled")),
			"total": len(tasks),
		},
		"alerts": campaign_alerts(metrics, pace),
		"brief_template": BRIEF_TEMPLATE,
		"can_edit": bool(doc.has_permission("write")),
		"can_see_money": can_see_money(),
	}


@frappe.whitelist(methods=["POST"])
def save_campaign_plan(campaign, values):
	values = frappe.parse_json(values) or {}
	refused = sorted(set(values) - set(PLAN_FIELDS))
	if refused:
		frappe.throw(_("The campaign plan can't change: {0}").format(", ".join(refused)))
	if "target_cpl" in values and not can_see_money():
		frappe.throw(_("Only managers can set a target cost per lead."), frappe.PermissionError)
	doc = frappe.get_doc("UTM Campaign", campaign)
	doc.check_permission("write")
	doc.update(values)
	doc.save()
	return get_campaign_plan(campaign)


def pacing(campaign, spend, on=None):
	budget = flt(campaign.get("budget"))
	start, end = campaign.get("start_date"), campaign.get("end_date")
	result = {"budget": budget, "spend": flt(spend), "expected_to_date": None, "projected": None, "pace_pct": None}
	if not budget:
		return {**result, "status": "No budget"}
	if not (start and end) or getdate(end) < getdate(start):
		return {**result, "status": "No dates"}
	days_total = date_diff(end, start) + 1
	days_elapsed = min(max(date_diff(on or today(), start) + 1, 0), days_total)
	result.update(days_total=days_total, days_elapsed=days_elapsed)
	if not days_elapsed:
		return {**result, "status": "Not started"}
	expected = flt(budget * days_elapsed / days_total, 2)
	ratio = flt(spend) / expected
	tolerance = settings.get("pacing_tolerance_pct") / 100
	status = "Over pace" if ratio > 1 + tolerance else "Under pace" if ratio < 1 - tolerance else "On pace"
	return {
		**result,
		"expected_to_date": expected,
		"projected": flt(flt(spend) / days_elapsed * days_total, 2),
		"pace_pct": flt(ratio * 100, 1),
		"status": status,
	}


def campaign_alerts(metrics, pace):
	alerts = []
	if pace["status"] in ("Over pace", "Under pace") and pace.get("pace_pct") is not None:
		alerts.append(_("{0}: {1}% of the spend expected by today").format(_(pace["status"]), pace["pace_pct"]))
	if metrics["over_target_cpl"]:
		alerts.append(
			_("Cost per lead {0} is above target {1}").format(fmt_money(metrics["cpl"]), fmt_money(metrics["target_cpl"]))
		)
	return alerts


def alert_campaigns():
	"""Daily: tell each live campaign's owner when it is off pace or above target CPL."""
	names = live_campaigns()
	if not names:
		return
	for metrics in get_campaign_metrics(campaigns=names):
		doc = frappe.get_doc("UTM Campaign", metrics["campaign"])
		for alert in campaign_alerts(metrics, pacing(doc, metrics["spend"])):
			subject = _("{0} is {1}").format(doc.name, alert[0].lower() + alert[1:])
			for user in campaign_recipients(metrics):
				notify_doc_user(user, "UTM Campaign", doc.name, subject)


def live_campaigns():
	if frappe.get_meta("UTM Campaign").has_field("campaign_status"):
		return frappe.get_all("UTM Campaign", filters={"campaign_status": "Live"}, pluck="name")
	# Before the marketing area's status exists, "running today" stands in for Live.
	return frappe.get_all(
		"UTM Campaign", filters={"start_date": ["<=", today()], "end_date": [">=", today()]}, pluck="name"
	)


def campaign_recipients(metrics):
	owner = metrics.get("campaign_owner")
	return [owner] if owner else marketing_managers()


def _without_money(pace):
	return {**pace, **dict.fromkeys(PACING_MONEY_KEYS)}

