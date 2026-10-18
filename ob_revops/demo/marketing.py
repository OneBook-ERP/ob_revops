"""Reference marketing work for `ob_revops.demo`: campaign plans, marketing
tasks, content pieces, event leads and ad spend. Nurture flows come from migrate
(`foundations.flows`), switched off.

Everything is made through the app's own paths (create_task, save_content,
create_inbound_lead, the launch checklist), so the pages show what real use
would produce. Every record made is added to `created`, which `demo.clear` reads.
"""

from datetime import datetime

import frappe
from frappe.utils import add_days, getdate, today

EVENT_CAMPAIGN = "Exhibition - CODISSIA Coimbatore 2026"
USD_TO_INR = 84

# name -> fields beyond the base CAMPAIGNS row in demo/__init__.py
CAMPAIGN_PLANS = {
	"Google Ads - ERP for Manufacturers": {
		"campaign_status": "Live",
		"offer": "Demo Request",
		"landing_page": "https://onebook.app/erp-for-manufacturing",
		"target_leads": 40,
		"target_mqls": 12,
		"target_cpl": 4500,
		"audience": "Owners and finance heads of 11-200 staff manufacturers in Tamil Nadu",
	},
	"Google Ads - ERPNext Implementation Brand": {
		"campaign_status": "Live",
		"offer": "Contact Form",
		"landing_page": "https://onebook.app/erpnext-implementation",
		"target_leads": 15,
		"target_mqls": 6,
		"target_cpl": 3000,
		"audience": "People searching for an ERPNext partner by name",
	},
	"Meta Ads - Tally Migration Lead Form": {
		"campaign_status": "Live",
		"offer": "Migration Assessment",
		"target_leads": 30,
		"target_mqls": 6,
		"target_cpl": 2500,
		"audience": "Tally users in manufacturing and trading, Tamil Nadu and Karnataka",
	},
	"LinkedIn Ads - CFO Finance Close": {
		"campaign_status": "Done",
		"offer": "Content Download",
		"landing_page": "https://onebook.app/month-end-close",
		"target_leads": 12,
		"target_mqls": 5,
		"target_cpl": 9000,
		"audience": "CFOs and finance controllers, 51-500 staff",
	},
	"ABM - Denmark 2026": {
		"campaign_status": "Live",
		"target_leads": 25,
		"target_mqls": 5,
		"audience": "Danish manufacturers, 20-200 staff, on legacy ERP",
	},
	"List Import - 2026-06-18 TN Manufacturers": {"campaign_status": "Done"},
	"List Import - 2026-08-01 Coimbatore Textiles": {"campaign_status": "Done"},
	"Webinar - GST e-Invoicing on ERPNext": {
		"campaign_status": "Done",
		"offer": "Webinar Registration",
		"target_leads": 40,
		"target_mqls": 8,
		"audience": "Accounts heads who file GST e-invoices",
	},
	"YouTube - ERPNext for Manufacturers": {
		"campaign_status": "Live",
		"offer": "Self Diagnose",
		"landing_page": "https://onebook.app/videos",
		"target_leads": 10,
		"target_mqls": 3,
	},
	EVENT_CAMPAIGN: {
		"campaign_status": "Live",
		"offer": "Demo Request",
		"target_leads": 20,
		"target_mqls": 6,
		"audience": "Machinery and textile manufacturers visiting the CODISSIA trade fair",
	},
	"Google Ads - Process Audit Q4": {
		"campaign_status": "Planned",
		"offer": "Process Audit",
		"landing_page": "https://onebook.app/process-audit",
		"target_leads": 25,
		"target_mqls": 10,
		"target_cpl": 5000,
		"audience": "Manufacturers with 51-200 staff still closing books in Excel",
	},
}

# (name, channel, start, end, budget, utm_source, utm_medium), same shape as demo.CAMPAIGNS
EXTRA_CAMPAIGNS = [
	(EVENT_CAMPAIGN, "Exhibition / Event", "2026-10-10", "2026-10-13", 75000, None, None),
	("Google Ads - Process Audit Q4", "Google Ads", "2026-11-01", "2026-12-31", 120000, "google", "cpc"),
]

# campaign -> (platform, account, daily spend in INR, cost per click, click-through rate, billed currency)
SPEND_PLAN = {
	"Google Ads - ERP for Manufacturers": ("Google Ads", "demo-123-456-7890", 1500, 38, 0.042, "INR"),
	"Google Ads - ERPNext Implementation Brand": ("Google Ads", "demo-123-456-7890", 330, 22, 0.081, "INR"),
	"Meta Ads - Tally Migration Lead Form": ("Meta Ads", "demo-act-998877", 1000, 9, 0.011, "INR"),
	"LinkedIn Ads - CFO Finance Close": ("LinkedIn Ads", "demo-li-5544", 2000, 310, 0.006, "USD"),
}

# (subject, internal project, task type, campaign, due in days from today)
MARKETING_TASKS = [
	("Weekly Google Ads search terms review", "Marketing – Paid", "Paid Campaign", "Google Ads - ERP for Manufacturers", 2),
	("Refresh Meta lead form creatives", "Marketing – Paid", "Paid Campaign", "Meta Ads - Tally Migration Lead Form", 4),
	("Build Process Audit landing page", "Marketing – Paid", "Paid Campaign", "Google Ads - Process Audit Q4", 10),
	("Book CODISSIA stall and print standees", "Marketing – Events", "Event", EVENT_CAMPAIGN, -9),
	("Follow up CODISSIA visitors within 48 hours", "Marketing – Events", "Event", EVENT_CAMPAIGN, 1),
	("Apollo sequence for Danish manufacturers", "Sales Ops – Outbound", "Outbound Sequence", "ABM - Denmark 2026", 5),
	("Monthly funnel report for leadership", "Sales Ops – Outbound", "Reporting", None, 14),
	("Fix title tags on ERP for manufacturing page", "Marketing – Content", "SEO", None, 6),
]

# (title, channel, publish date or None, utm_content tag, campaign)
CONTENT = [
	("ERPNext for manufacturers: full walkthrough", "YouTube", "2026-08-05", "yt-erpnext-manufacturing", "YouTube - ERPNext for Manufacturers"),
	("Tally to ERPNext in 30 days", "YouTube", "2026-09-10", "yt-tally-migration", "YouTube - ERPNext for Manufacturers"),
	("GST e-invoicing checklist", "Blog", "2026-08-12", "blog-gst-einvoicing", "Webinar - GST e-Invoicing on ERPNext"),
	("Month-end close in 3 days", "LinkedIn", "2026-09-22", "li-month-end-close", "LinkedIn Ads - CFO Finance Close"),
	("Batch tracking for textile mills", "Blog", "2026-10-08", "blog-batch-tracking", None),
	("A go-live week, behind the scenes", "Instagram", "2026-10-24", "ig-go-live-week", None),
	("October newsletter", "Newsletter", "2026-10-30", "nl-2026-10", None),
	("Webinar: MRP on ERPNext", "Webinar", None, "web-mrp", None),
]
YOUTUBE_TAGS = ["yt-erpnext-manufacturing", "yt-tally-migration"]

# (first, last, organization, title, note)
EVENT_VISITORS = [
	("Balaji", "Venkatesh", "Kovai Precision Castings", "Managing Director", "Two plants, wants job-work tracking. Call after Diwali."),
	("Sangeetha", "Ramalingam", "Sri Murugan Spinners", "Accounts Head", "On Tally Prime, GST e-invoicing pain. Asked for pricing."),
	("Dinesh", "Palanisamy", "Annur Pump Industries", "Operations Head", "Runs Excel for inventory. Demo next week."),
	("Kavitha", "Selvaraj", "Tiruppur Knit Exports", "Director", "Export docs and batch costing. Warm."),
	("Rajesh", "Kannan", "Kongu Gear Works", "Owner", "Just browsing, 8 staff."),
	("Muthu", "Arumugam", "Pollachi Agro Machines", "CFO", "Evaluating Zoho too. Wants a process audit."),
]


def campaign_values(name, owners):
	values = dict(CAMPAIGN_PLANS.get(name, {}))
	if owners:
		values["campaign_owner"] = owners[sum(map(ord, name)) % len(owners)]
	return values


def seed_work(rng, created, owners, campaigns):
	"""After the leads: event visitors, spend, tasks, content and launch checklists."""
	for serial, visitor in enumerate(EVENT_VISITORS, start=1):
		created["CRM Lead"].append(_event_lead(rng, serial, visitor, owners, created))
	for campaign, plan in SPEND_PLAN.items():
		if campaign in campaigns:
			created["Ad Spend Daily"] += _spend_rows(rng, campaign, plan)
	created["Organic Metric Daily"] += _organic_rows(rng)
	from ob_revops.cycle.launch import create_launch_checklist

	# Before any other campaign task: the checklist is made only for a campaign with none.
	for name in campaigns:
		if CAMPAIGN_PLANS.get(name, {}).get("campaign_status") == "Live":
			created["Task"] += create_launch_checklist(name)
	created["Task"] += _marketing_tasks(owners, campaigns)
	created["Task"] += _content_pieces(campaigns)


def _event_lead(rng, serial, visitor, owners, created):
	from ob_revops.marketing.capture import create_inbound_lead

	first, last, organization, title, note = visitor
	owner = owners[serial % len(owners)]
	result = create_inbound_lead(
		{
			"first_name": first,
			"last_name": last,
			"email": f"{first.lower()}.{last.lower()}.event{serial}@example.com",
			"mobile_no": f"+91 90001 {serial:05d}",
			"organization": organization,
			"job_title": title,
		},
		source="Exhibition / Event",
		campaign=EVENT_CAMPAIGN,
		extra={"lead_owner": owner, "industry": "Manufacturing", "territory": "Coimbatore"},
	)
	lead = result["lead"]
	met = datetime(2026, 10, 10 + serial % 4, rng.randint(10, 17), rng.randint(0, 59))
	frappe.db.set_value("CRM Lead", lead, {"creation": met, "modified": met}, update_modified=False)
	note_doc = frappe.get_doc(
		{"doctype": "FCRM Note", "title": "Met at event", "content": f"<p>{note}</p>", "reference_doctype": "CRM Lead", "reference_docname": lead}
	).insert(ignore_permissions=True)
	created["FCRM Note"].append(note_doc.name)
	return lead


def _spend_rows(rng, campaign, plan):
	platform, account, daily_inr, cpc, ctr, currency = plan
	start, end = frappe.db.get_value("UTM Campaign", campaign, ["start_date", "end_date"])
	last = min(getdate(end), getdate(add_days(today(), -1)))
	names, day = [], getdate(start)
	while day <= last:
		spend_inr = round(daily_inr * rng.uniform(0.7, 1.3), 2)
		clicks = max(1, round(spend_inr / cpc))
		row = frappe.get_doc(
			{
				"doctype": "Ad Spend Daily",
				"date": day,
				"platform": platform,
				"account_id": account,
				"campaign": campaign,
				"platform_campaign_id": f"demo-{frappe.scrub(campaign)}",
				"platform_campaign_name": campaign,
				"impressions": round(clicks / ctr),
				"clicks": clicks,
				"spend": round(spend_inr / USD_TO_INR, 2) if currency == "USD" else spend_inr,
				"currency": currency,
				"spend_inr": spend_inr,
				"platform_leads": 1 if rng.random() < 0.25 else 0,
			}
		).insert(ignore_permissions=True)
		names.append(row.name)
		day = add_days(day, 1)
	return names


def _organic_rows(rng):
	names = []
	for week in range(12):
		day = add_days(getdate("2026-07-27"), week * 7)
		for platform, entity, metric, base in (
			("GA4", "onebook.app", "sessions", 1800),
			("Search Console", "onebook.app", "clicks", 420),
			("YouTube", "OneBook", "views", 2600),
			("LinkedIn Page", "OneBook", "impressions", 5200),
		):
			row = frappe.get_doc(
				{
					"doctype": "Organic Metric Daily",
					"date": day,
					"platform": platform,
					"entity_type": "account",
					"entity": entity,
					"metric": metric,
					"value": round(base * (1 + week * 0.04) * rng.uniform(0.85, 1.15)),
				}
			).insert(ignore_permissions=True)
			names.append(row.name)
	return names


def _marketing_tasks(owners, campaigns):
	from ob_revops.tasks.marketing import create_task

	names = []
	for index, (subject, project_name, task_type, campaign, due_in) in enumerate(MARKETING_TASKS):
		project = frappe.db.get_value("Project", {"project_name": project_name})
		if not project:
			continue
		card = create_task(
			subject=subject,
			project=project,
			campaign=campaign if campaign in campaigns else None,
			task_type=task_type if frappe.db.exists("Task Type", task_type) else None,
			assignee=owners[index % len(owners)],
			exp_end_date=add_days(today(), due_in),
		)
		names.append(card["name"])
	return names


def _content_pieces(campaigns):
	from ob_revops.marketing.content import save_content

	return [
		save_content(
			{
				"subject": title,
				"content_channel": channel,
				"publish_date": publish,
				"content_utm": tag,
				"content_url": f"https://onebook.app/c/{tag}" if publish and getdate(publish) <= getdate(today()) else None,
				"context_record": campaign if campaign in campaigns else None,
			}
		)
		for title, channel, publish, tag, campaign in CONTENT
	]


def clear(created, started_on):
	"""What the seed made here, plus what the app made in reaction to the seed:
	launch checklists, win hand-offs and win-back tasks."""
	leads, deals = created.get("CRM Lead", []), created.get("CRM Deal", [])
	campaigns = created.get("UTM Campaign", [])
	handed_off = frappe.get_all(
		"CRM Deal", filters={"name": ["in", deals or [""]]}, fields=["won_project", "contract", "erpnext_customer"]
	)
	projects = _made_since("Project", [row.won_project for row in handed_off], started_on)
	tasks = set(created.get("Task", []))
	tasks.update(frappe.get_all("Task", filters={"context_doctype": "UTM Campaign", "context_record": ["in", campaigns or [""]]}, pluck="name"))
	tasks.update(frappe.get_all("Task", filters={"project": ["in", projects or [""]]}, pluck="name"))
	crm_tasks = frappe.get_all("CRM Task", filters={"reference_docname": ["in", [*leads, *deals] or [""]]}, pluck="name")

	delete_all("CRM Task", crm_tasks)
	delete_all("Task", tasks)
	for doctype in ("Ad Spend Daily", "Organic Metric Daily"):
		delete_all(doctype, created.get(doctype, []))
	return {
		"Contract": _made_since("Contract", [row.contract for row in handed_off], started_on),
		"Project": projects,
		"Customer": _made_since("Customer", [row.erpnext_customer for row in handed_off], started_on),
	}


def _made_since(doctype, names, started_on):
	"""Only records the seed's own saves created; a hand-off may reuse a real customer."""
	names = [name for name in names if name]
	return frappe.get_all(doctype, filters={"name": ["in", names or [""]], "creation": [">=", started_on]}, pluck="name")


def delete_all(doctype, names):
	for name in names:
		if frappe.db.exists(doctype, name):
			frappe.delete_doc(doctype, name, force=True, ignore_permissions=True, delete_permanently=True)
