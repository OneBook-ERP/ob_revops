"""Nurture: leads that went quiet come back to their owner.

Two daily checks. An open lead nobody has touched for `reengage_after_days`
gets `revisit_on` = today, which puts it in its owner's My Day, plus a CRM alert.
A Nurture lead whose revisit date has passed is flagged to its owner.

A touch is the lead being saved or any email, note, call or CRM task on it. The
flag writes `revisit_on` without bumping `modified`, so flagging is not itself a
touch; a revisit planned after the last touch means the owner already has it.
"""

import frappe
from frappe import _
from frappe.utils import add_days, format_date, today

from ob_revops.cycle import settings
from ob_revops.cycle.notify import notify_lead_user

# Nurture (On Hold) has its own revisit date; Won and Lost are finished.
REENGAGE_STATUS_TYPES = ("Open", "Ongoing")

LAST_TOUCHED = """
	greatest(
		l.modified,
		coalesce((select max(c.creation) from `tabCommunication` c
			where c.reference_doctype = 'CRM Lead' and c.reference_name = l.name), l.modified),
		coalesce((select max(n.modified) from `tabFCRM Note` n
			where n.reference_doctype = 'CRM Lead' and n.reference_docname = l.name), l.modified),
		coalesce((select max(k.creation) from `tabCRM Call Log` k
			where k.reference_doctype = 'CRM Lead' and k.reference_docname = l.name), l.modified),
		coalesce((select max(t.modified) from `tabCRM Task` t
			where t.reference_doctype = 'CRM Lead' and t.reference_docname = l.name), l.modified)
	)
"""


def flag_untouched_leads():
	for lead in untouched_leads():
		frappe.db.set_value("CRM Lead", lead.name, "revisit_on", today(), update_modified=False)
		notify_lead_user(
			lead.lead_owner,
			lead.name,
			_("{0} has had no activity since {1}: it is back in your day").format(
				lead.lead_name or lead.name, format_date(lead.last_touched)
			),
		)


def flag_overdue_nurture():
	for lead in overdue_nurture():
		notify_lead_user(
			lead.lead_owner,
			lead.name,
			_("Nurture lead {0} was due back on {1}").format(lead.lead_name or lead.name, format_date(lead.revisit_on)),
		)


@frappe.whitelist()
def get_nurture_queue():
	"""Leads flagged for re-engagement and Nurture leads past their revisit date,
	limited to the leads the caller can read."""
	frappe.has_permission("CRM Lead", "read", throw=True)
	readable = set(
		frappe.get_list("CRM Lead", filters={"revisit_on": ["<=", today()]}, pluck="name", limit_page_length=0)
	)
	return {
		"reengage": [row for row in _due_reengagement() if row.name in readable],
		"overdue_nurture": [row for row in overdue_nurture() if row.name in readable],
	}


def untouched_leads():
	cutoff = add_days(today(), -settings.get("reengage_after_days"))
	return frappe.db.sql(
		f"""
		select * from (
			select l.name, l.lead_name, l.lead_owner, l.status, l.revisit_on, {LAST_TOUCHED} as last_touched
			from `tabCRM Lead` l
			join `tabCRM Lead Status` s on s.name = l.status
			where s.type in %(types)s and ifnull(l.lead_owner, '') != ''
		) leads
		where last_touched < %(cutoff)s and (revisit_on is null or revisit_on < date(last_touched))
		""",
		{"types": REENGAGE_STATUS_TYPES, "cutoff": cutoff},
		as_dict=True,
	)


def overdue_nurture():
	return frappe.db.sql(
		"""
		select l.name, l.lead_name, l.lead_owner, l.status, l.revisit_on
		from `tabCRM Lead` l
		join `tabCRM Lead Status` s on s.name = l.status
		where s.type = 'On Hold' and l.revisit_on < %(today)s
		order by l.revisit_on
		""",
		{"today": today()},
		as_dict=True,
	)


def _due_reengagement():
	return frappe.db.sql(
		"""
		select l.name, l.lead_name, l.lead_owner, l.status, l.revisit_on
		from `tabCRM Lead` l
		join `tabCRM Lead Status` s on s.name = l.status
		where s.type in %(types)s and l.revisit_on <= %(today)s
		order by l.revisit_on
		""",
		{"types": REENGAGE_STATUS_TYPES, "today": today()},
		as_dict=True,
	)
