"""Content calendar and content -> leads.

A piece of content is an ob_projects Task with a content channel: it gets planned
and done like any other marketing task, and the calendar is just those tasks by
publish date. A lead is credited to a piece when it arrived with the piece's
utm_content tag; what people say themselves ("heard about us") sits beside it,
because UTMs miss word of mouth.
"""

import calendar

import frappe
from frappe import _
from frappe.utils import cint, cstr, getdate

from ob_revops.fields.marketing import CONTENT_CHANNELS

CONTENT_PROJECT = "Marketing – Content"
FIELDS = ["name", "subject", "status", "content_channel", "publish_date", "content_url", "content_utm", "project", "_assign", "context_record"]
EDITABLE = ("subject", "content_channel", "publish_date", "content_url", "content_utm", "description", "project", "context_record")


@frappe.whitelist()
def get_calendar(month):
	"""month: YYYY-MM. Scheduled pieces in that month, and every piece without a date."""
	frappe.has_permission("Task", "read", throw=True)
	year, number = (int(part) for part in cstr(month).split("-")[:2])
	first = f"{year}-{number:02d}-01"
	last = f"{year}-{number:02d}-{calendar.monthrange(year, number)[1]:02d}"
	scheduled = frappe.get_list(
		"Task",
		filters={"content_channel": ["is", "set"], "publish_date": ["between", [first, last]]},
		fields=FIELDS,
		order_by="publish_date asc",
		limit=500,
	)
	unscheduled = frappe.get_list(
		"Task",
		filters={"content_channel": ["is", "set"], "publish_date": ["is", "not set"], "status": ["not in", ["Completed", "Cancelled"]]},
		fields=FIELDS,
		order_by="modified desc",
		limit=200,
	)
	return {"month": f"{year}-{number:02d}", "scheduled": scheduled, "unscheduled": unscheduled, "channels": CONTENT_CHANNELS}


@frappe.whitelist(methods=["POST"])
def save_content(values, name=None):
	values = frappe.parse_json(values) if isinstance(values, str) else dict(values)
	doc = frappe.get_doc("Task", name) if name else frappe.new_doc("Task")
	for field in EDITABLE:
		if field in values:
			doc.set(field, values[field] or None)
	if not doc.subject:
		frappe.throw(_("Give the piece a title."))
	if not doc.content_channel:
		frappe.throw(_("Pick the channel it goes out on."))
	if doc.content_channel not in CONTENT_CHANNELS:
		frappe.throw(_("Unknown channel {0}.").format(doc.content_channel))
	if doc.context_record and not doc.context_doctype:
		doc.context_doctype = "UTM Campaign"
	if not doc.project and frappe.db.exists("Project", {"project_name": CONTENT_PROJECT}):
		doc.project = frappe.db.get_value("Project", {"project_name": CONTENT_PROJECT})
	doc.content_utm = cstr(doc.content_utm).strip() or None
	doc.save()
	return doc.name


@frappe.whitelist()
def content_leads(from_date=None, to_date=None):
	"""Leads, MQLs and deals per content piece (matched on utm_content), and the
	self-reported answers, for leads created in the window."""
	frappe.has_permission("CRM Lead", "read", throw=True)
	window, values = "", {}
	if from_date:
		window += " and l.creation >= %(from_date)s"
		values["from_date"] = getdate(from_date)
	if to_date:
		window += " and l.creation < date_add(%(to_date)s, interval 1 day)"
		values["to_date"] = getdate(to_date)
	pieces = frappe.db.sql(
		f"""select t.name, t.subject, t.content_channel, t.publish_date, t.content_url, t.content_utm,
			count(distinct l.name) as leads, count(distinct case when l.mql = 1 then l.name end) as mqls,
			count(distinct d.name) as deals
		from `tabTask` t
		left join `tabCRM Lead` l on l.utm_content = t.content_utm {window}
		left join `tabCRM Deal` d on d.lead = l.name
		where coalesce(t.content_utm, '') != ''
		group by t.name order by leads desc, t.publish_date desc limit 200""",
		values,
		as_dict=True,
	)
	self_reported = frappe.db.sql(
		f"""select lower(trim(l.heard_about_us)) as answer, count(*) as leads, coalesce(sum(l.mql), 0) as mqls
		from `tabCRM Lead` l where coalesce(trim(l.heard_about_us), '') != '' {window}
		group by answer order by leads desc limit 50""",
		values,
		as_dict=True,
	)
	untagged = frappe.db.sql(
		f"""select l.utm_content as tag, count(*) as leads from `tabCRM Lead` l
		where coalesce(l.utm_content, '') != '' {window}
			and not exists (select 1 from `tabTask` t where t.content_utm = l.utm_content)
		group by l.utm_content order by leads desc limit 50""",
		values,
		as_dict=True,
	)
	for row in pieces:
		row["mqls"] = cint(row["mqls"])
	return {"pieces": pieces, "self_reported": self_reported, "untagged": untagged}
