"""The Marketing Cycle board: every campaign still in play, stage by stage.

Each campaign gets one cell per stage (Plan, Launch, Capture, Qualify, Nurture,
Hand-off, Measure, Optimise) with its numbers against target, and a current
stage. Plan and Launch come in order; once live, a campaign sits at the furthest
of Capture (no leads yet), Qualify (leads, no MQLs) and Hand-off (MQLs). Paused
campaigns sit at Optimise. Nurture is a column, not a position: it runs alongside.

Cell `state` is one of done / active / attention / todo.
"""

import frappe

from ob_revops.cycle.launch import CONTEXT_DOCTYPE
from ob_revops.cycle.measure import can_see_money, get_campaign_metrics
from ob_revops.cycle.plan import BRIEF_PROMPT, pacing

STAGES = ("Plan", "Launch", "Capture", "Qualify", "Nurture", "Hand-off", "Measure", "Optimise")
FINISHED_TASK_STATUSES = ("Completed", "Cancelled")


@frappe.whitelist()
def get_cycle_board(include_done=False):
	frappe.has_permission("UTM Campaign", "read", throw=True)
	names = _campaigns_in_play(frappe.parse_json(include_done) if isinstance(include_done, str) else include_done)
	if not names:
		return {"stages": STAGES, "campaigns": [], "can_see_money": can_see_money()}
	metrics = get_campaign_metrics(campaigns=names)
	docs = {
		row.name: row
		for row in frappe.get_all(
			"UTM Campaign",
			filters={"name": ["in", names]},
			fields=["name", "brief", "budget", "start_date", "end_date"],
		)
	}
	tasks = _launch_counts(names)
	nurture = _nurture_counts(names)
	handoff = _handoff_counts(names)
	money = can_see_money()
	campaigns = [
		_row(m, docs[m["campaign"]], tasks.get(m["campaign"], {}), nurture.get(m["campaign"], {}), handoff.get(m["campaign"], {}), money)
		for m in metrics
	]
	return {"stages": STAGES, "campaigns": campaigns, "can_see_money": money}


def _campaigns_in_play(include_done):
	filters = {}
	if not include_done and frappe.get_meta("UTM Campaign").has_field("campaign_status"):
		filters["campaign_status"] = ["!=", "Done"]
	return frappe.get_list("UTM Campaign", filters=filters, pluck="name", limit_page_length=0)


def _row(metrics, doc, tasks, nurture, handoff, money):
	pace = pacing(doc, metrics["spend"])
	stages = {
		"plan": _plan_cell(metrics, doc),
		"launch": _launch_cell(metrics, tasks),
		"capture": _target_cell(metrics["leads"], metrics["target_leads"]),
		"qualify": _target_cell(metrics["mqls"], metrics["target_mqls"]),
		"nurture": {
			"value": nurture.get("nurture", 0),
			"overdue": nurture.get("overdue", 0),
			"state": "attention" if nurture.get("overdue") else ("active" if nurture.get("nurture") else "todo"),
		},
		"handoff": {
			"pending": handoff.get("Pending", 0),
			"met": handoff.get("Met", 0),
			"breached": handoff.get("Breached", 0),
			"state": "attention" if handoff.get("Breached") else ("active" if handoff.get("Pending") else ("done" if handoff.get("Met") else "todo")),
		},
		"measure": {
			"spend": metrics["spend"] if money else None,
			"cpl": metrics["cpl"],
			"cost_per_mql": metrics["cost_per_mql"],
			"sqls": metrics["sqls"],
			"state": "active" if metrics["leads"] else "todo",
		},
		"optimise": {
			"pacing": pace["status"],
			"pace_pct": pace.get("pace_pct") if money else None,
			"over_target_cpl": metrics["over_target_cpl"],
			"state": "attention" if metrics["over_target_cpl"] or pace["status"] in ("Over pace", "Under pace") else "todo",
		},
	}
	return {**metrics, "stage": _current_stage(metrics, stages), "stages": stages}


def _plan_cell(metrics, doc):
	missing = [
		label
		for label, present in (
			("brief", doc.brief and BRIEF_PROMPT not in doc.brief),
			("budget", doc.budget),
			("dates", doc.start_date and doc.end_date),
			("lead target", metrics["target_leads"]),
			("MQL target", metrics["target_mqls"]),
		)
		if not present
	]
	return {"missing": missing, "state": "todo" if missing else "done"}


def _launch_cell(metrics, tasks):
	total, done = tasks.get("total", 0), tasks.get("done", 0)
	live = metrics.get("campaign_status") in ("Live", "Paused", "Done")
	if total and done == total:
		state = "done"
	elif total:
		state = "active"
	else:
		state = "attention" if live else "todo"
	return {"done": done, "total": total, "state": state}


def _target_cell(value, target):
	if target and value >= target:
		state = "done"
	else:
		state = "active" if value else "todo"
	return {"value": value, "target": target or None, "state": state}


def _current_stage(metrics, stages):
	status = metrics.get("campaign_status")
	if stages["plan"]["state"] == "todo":
		return "Plan"
	if status in (None, "", "Planned") or stages["launch"]["state"] == "active":
		return "Launch"
	if status == "Paused":
		return "Optimise"
	if status == "Done":
		return "Measure"
	if metrics["mqls"]:
		return "Hand-off"
	return "Qualify" if metrics["leads"] else "Capture"


def _launch_counts(names):
	rows = frappe.db.sql(
		"""
		select context_record as campaign, count(*) as total,
			sum(status in %(finished)s) as done
		from `tabTask`
		where context_doctype = %(doctype)s and context_record in %(names)s
		group by context_record
		""",
		{"names": names, "doctype": CONTEXT_DOCTYPE, "finished": FINISHED_TASK_STATUSES},
		as_dict=True,
	)
	return {row.campaign: {"total": int(row.total), "done": int(row.done or 0)} for row in rows}


def _nurture_counts(names):
	rows = frappe.db.sql(
		"""
		select l.campaign, count(*) as nurture, sum(l.revisit_on < curdate()) as overdue
		from `tabCRM Lead` l join `tabCRM Lead Status` s on s.name = l.status
		where s.type = 'On Hold' and l.campaign in %(names)s
		group by l.campaign
		""",
		{"names": names},
		as_dict=True,
	)
	return {row.campaign: {"nurture": int(row.nurture), "overdue": int(row.overdue or 0)} for row in rows}


def _handoff_counts(names):
	rows = frappe.db.sql(
		"""
		select campaign, handoff_sla, count(*) as n from `tabCRM Lead`
		where campaign in %(names)s and ifnull(handoff_sla, '') != ''
		group by campaign, handoff_sla
		""",
		{"names": names},
		as_dict=True,
	)
	counts = {}
	for row in rows:
		counts.setdefault(row.campaign, {})[row.handoff_sla] = int(row.n)
	return counts
