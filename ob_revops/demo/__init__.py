"""Reference data for development sites.

Synthetic leads, deals, campaigns and tasks shaped like atom's real mix — list
imports that mostly go nowhere, paid and website leads that carry an offer and
touch data, referrals that convert — so every screen and metric has something to
show. Nobody here is real: names are generated, emails are @example.com and
phone numbers sit in the +91 90000 range. Marketing work (campaign plans,
tasks, content, event leads, spend) comes from `demo.marketing`.

	bench --site project.localhost execute ob_revops.demo.seed
	bench --site project.localhost execute ob_revops.demo.clear
"""

import json
import random
from datetime import datetime, timedelta

import frappe
from frappe.utils import add_days, getdate, now_datetime, today

from ob_revops.demo import marketing

STATE_KEY = "ob_revops_demo"
SEED = 2026

OWNERS = [
	"harris@example.com",
	"leo.daniel@example.com",
	"akhil@example.com",
	"jagdish@example.com",
	"surya@example.com",
]
TERRITORIES = ["Chennai", "Coimbatore", "Madurai", "Salem", "Trichy", "Tiruppur", "Bengaluru", "Denmark"]
INDUSTRIES = [
	"Manufacturing",
	"Manufacturing",
	"Retail & Wholesale",
	"Retail & Wholesale",
	"Education",
	"Food",
	"Automotive",
	"Apparel & Accessories",
	"Service",
	"Health Care",
]
EMPLOYEES = ["1-10", "11-50", "11-50", "51-200", "51-200", "201-500"]
FIRST_NAMES = [
	"Arun", "Priya", "Karthik", "Divya", "Senthil", "Lakshmi", "Vignesh", "Meena", "Ramesh",
	"Anitha", "Suresh", "Kavya", "Prakash", "Deepa", "Mohan", "Revathi", "Ganesh", "Nandhini",
]
LAST_NAMES = ["Kumar", "Raj", "Subramanian", "Natarajan", "Iyer", "Pillai", "Krishnan", "Murugan", "Rao"]
DANISH_FIRST = ["Mads", "Freja", "Lars", "Ida", "Søren", "Emma"]
DANISH_LAST = ["Jensen", "Nielsen", "Hansen", "Pedersen", "Larsen"]
ORG_PREFIX = ["Sri Kaveri", "Annai", "Vel", "Kongu", "Sakthi", "Lotus", "Bharathi", "Everest", "Pandian", "Nila"]
ORG_SUFFIX = ["Textiles", "Agro Foods", "Engineering Works", "Polymers", "Traders", "Auto Components", "Spinning Mills", "Distributors", "Academy", "Foundry"]
JOB_TITLES = ["Managing Director", "Owner", "CFO", "Operations Head", "Accounts Manager", "Director", "IT Manager"]

# (name, channel, start, end, budget, utm_source, utm_medium)
CAMPAIGNS = [
	("Google Ads - ERP for Manufacturers", "Google Ads", "2026-07-01", "2026-10-31", 180000, "google", "cpc"),
	("Google Ads - ERPNext Implementation Brand", "Google Ads", "2026-06-15", "2026-12-31", 60000, "google", "cpc"),
	("Meta Ads - Tally Migration Lead Form", "Meta Ads", "2026-08-01", "2026-10-31", 90000, "facebook", "paid_social"),
	("LinkedIn Ads - CFO Finance Close", "LinkedIn Ads", "2026-08-15", "2026-10-15", 120000, "linkedin", "paid_social"),
	("ABM - Denmark 2026", "ABM", "2026-09-01", "2026-12-31", 0, None, None),
	("List Import - 2026-06-18 TN Manufacturers", "List Import", "2026-06-18", "2026-06-18", 0, None, None),
	("List Import - 2026-08-01 Coimbatore Textiles", "List Import", "2026-08-01", "2026-08-01", 0, None, None),
	("Webinar - GST e-Invoicing on ERPNext", "Webinar", "2026-08-20", "2026-08-20", 15000, None, None),
	("YouTube - ERPNext for Manufacturers", "YouTube", "2026-06-01", "2026-12-31", 0, "youtube", "organic"),
	*marketing.EXTRA_CAMPAIGNS,
]

# How each kind of lead tends to end: outcome -> weight.
OUTCOMES = {
	"cold": {"new": 35, "attempting": 25, "connected": 10, "nurture": 5, "qualified": 3, "disqualified": 22},
	"outbound": {"new": 20, "attempting": 30, "connected": 20, "nurture": 10, "qualified": 10, "disqualified": 10},
	"inbound": {"new": 10, "attempting": 15, "connected": 20, "nurture": 15, "qualified": 22, "disqualified": 18},
	"warm": {"attempting": 10, "connected": 20, "nurture": 15, "qualified": 45, "disqualified": 10},
}

# (channel, count, outcome profile, campaign, offers, created between, utm_content style)
LEAD_PLAN = [
	("List Import", 18, "cold", "List Import - 2026-06-18 TN Manufacturers", [], ("2026-06-18", "2026-06-18")),
	("List Import", 14, "cold", "List Import - 2026-08-01 Coimbatore Textiles", [], ("2026-08-01", "2026-08-01")),
	("Google Ads", 10, "inbound", "Google Ads - ERP for Manufacturers", ["Demo Request", "Pricing / Quote", "Free Trial"], ("2026-07-02", "2026-10-07")),
	("Google Ads", 4, "inbound", "Google Ads - ERPNext Implementation Brand", ["Demo Request", "Contact Form"], ("2026-06-20", "2026-10-06")),
	("Facebook", 5, "inbound", "Meta Ads - Tally Migration Lead Form", [], ("2026-08-03", "2026-10-05")),
	("Meta Ads", 3, "inbound", "Meta Ads - Tally Migration Lead Form", ["Migration Assessment"], ("2026-08-05", "2026-10-04")),
	("LinkedIn Ads", 4, "inbound", "LinkedIn Ads - CFO Finance Close", ["Content Download", "Demo Request"], ("2026-08-16", "2026-10-07")),
	("Website - Search", 7, "inbound", None, ["Process Audit", "Self Diagnose", "Content Download", "Demo Request"], ("2026-06-05", "2026-10-07")),
	("Website - Direct", 3, "inbound", None, ["Pricing / Quote", "Contact Form"], ("2026-06-10", "2026-10-02")),
	("YouTube", 4, "inbound", "YouTube - ERPNext for Manufacturers", ["Self Diagnose", "WhatsApp Chat"], ("2026-06-12", "2026-10-03")),
	("Webinar", 4, "inbound", "Webinar - GST e-Invoicing on ERPNext", ["Webinar Registration"], ("2026-08-14", "2026-08-20")),
	("ABM", 8, "outbound", "ABM - Denmark 2026", [], ("2026-09-08", "2026-09-12")),
	("Cold Call", 6, "outbound", None, [], ("2026-06-08", "2026-10-06")),
	("Cold Email (Apollo)", 5, "outbound", None, [], ("2026-07-10", "2026-10-06")),
	("LinkedIn Outreach", 3, "outbound", None, [], ("2026-07-15", "2026-09-30")),
	("Customer Referral", 3, "warm", None, [], ("2026-06-15", "2026-09-25")),
	("CA / Accountant Partner", 2, "warm", None, [], ("2026-07-01", "2026-09-20")),
	("Personal Network", 2, "warm", None, [], ("2026-06-20", "2026-08-30")),
]

LEAD_PATHS = {
	"new": ["New"],
	"attempting": ["New", "Attempting Contact"],
	"connected": ["New", "Attempting Contact", "Connected"],
	"nurture": ["New", "Attempting Contact", "Connected", "Nurture"],
	"qualified": ["New", "Attempting Contact", "Connected", "Qualified"],
	"disqualified": ["New", "Attempting Contact", "Disqualified"],
}
DISQUALIFY_REASONS = ["Not ICP", "Different Need", "Junk / Invalid Contact", "Unresponsive", "Duplicate"]

DEAL_LADDER = ["Meeting to Book", "Discovery Done", "Demo / Process Audit", "Proposal Sent", "Negotiation", "Ready to Close", "Won"]
DEAL_OUTCOMES = {"Won": 30, "Lost": 20, "Stalled": 10, "Discovery Done": 10, "Demo / Process Audit": 10, "Proposal Sent": 12, "Negotiation": 8}
DEAL_LOST = [("Pricing", None), ("Competition", "Tally"), ("Competition", "Zoho"), ("Competition", "Odoo"), ("Budget Constraints", None), ("Built In-house / Stayed on Excel", None)]

HEARD = [
	"Saw the YouTube video on GST e-invoicing",
	"Our auditor recommended OneBook",
	"Searched for ERPNext implementation partner",
	"A friend in the textile association",
	"LinkedIn post about month-end close",
]
TASKS = ["Call back to fix a demo slot", "Send proposal", "Share manufacturing case study", "Follow up on pricing", "Book process audit visit"]


def seed():
	_guard()
	if frappe.db.get_default(STATE_KEY):
		print("Reference data already exists. Run ob_revops.demo.clear first.")
		return

	rng = random.Random(SEED)
	frappe.flags.mute_emails = True
	started_on = str(now_datetime())
	owners = _owners()
	created = {
		doctype: []
		for doctype in (
			"CRM Territory", "UTM Campaign", "CRM Lead", "CRM Deal", "CRM Task", "FCRM Note", "Task",
			"Ad Spend Daily", "Organic Metric Daily",
		)
	}

	for territory in TERRITORIES:
		if not frappe.db.exists("CRM Territory", territory):
			frappe.get_doc({"doctype": "CRM Territory", "territory_name": territory}).insert(ignore_permissions=True)
			created["CRM Territory"].append(territory)
	for name, channel, start, end, budget, *_ in CAMPAIGNS:
		if not frappe.db.exists("UTM Campaign", name):
			frappe.get_doc(
				{
					"doctype": "UTM Campaign",
					"__newname": name,
					"slug": frappe.scrub(name).replace("_", "-"),
					"channel": channel,
					"start_date": start,
					"end_date": end,
					"budget": budget,
					**marketing.campaign_values(name, owners),
				}
			).insert(ignore_permissions=True)
			created["UTM Campaign"].append(name)

	serial = 0
	for channel, count, profile, campaign, offers, (start, end) in LEAD_PLAN:
		for _ in range(count):
			serial += 1
			created_on = _random_moment(rng, start, end)
			outcome = _weighted(rng, OUTCOMES[profile])
			lead = _make_lead(rng, serial, channel, campaign, offers, outcome, owners)
			path = LEAD_PATHS[outcome]
			_backdate(lead.doctype, lead.name, created_on)
			created["CRM Lead"].append(lead.name)

			if outcome == "qualified":
				deal_name, deal_path, deal_start = _make_deal(rng, lead, created_on)
				created["CRM Deal"].append(deal_name)
				_rewrite_log("CRM Deal", "CRM Deal Status", deal_name, deal_path, deal_start, rng)
			_rewrite_log("CRM Lead", "CRM Lead Status", lead.name, path, created_on, rng)

			if rng.random() < 0.3 and outcome not in ("new", "disqualified"):
				created["CRM Task"].append(_make_task(rng, lead, created_on))

	for deal in created["CRM Deal"][:6]:
		created["FCRM Note"].append(_make_note(rng, deal))
	marketing.seed_work(rng, created, owners, created["UTM Campaign"])

	frappe.db.set_default(STATE_KEY, json.dumps({**created, "started_on": started_on}))
	frappe.db.commit()
	print({doctype: len(names) for doctype, names in created.items()})


def clear():
	_guard()
	state = frappe.db.get_default(STATE_KEY)
	if not state:
		print("No reference data recorded.")
		return
	created = json.loads(state)
	deals = created.get("CRM Deal", [])
	contacts = {c for d in deals for c in frappe.get_all("CRM Contacts", {"parent": d}, pluck="contact")}
	orgs = {o for o in frappe.get_all("CRM Deal", {"name": ["in", deals or [""]]}, pluck="organization") if o}
	handed_off = marketing.clear(created, created.get("started_on") or "2000-01-01")

	for doctype in ("FCRM Note", "CRM Deal", "CRM Lead"):
		marketing.delete_all(doctype, created.get(doctype, []))
	for doctype in ("Contract", "Project", "Customer"):
		marketing.delete_all(doctype, handed_off[doctype])
	marketing.delete_all("Contact", contacts)
	marketing.delete_all("CRM Organization", orgs)
	for doctype in ("UTM Campaign", "CRM Territory"):
		marketing.delete_all(doctype, created.get(doctype, []))

	frappe.db.set_default(STATE_KEY, None)
	frappe.db.commit()
	print("Reference data removed.")


def _guard():
	if not (frappe.conf.developer_mode or frappe.local.site.endswith(".localhost")):
		frappe.throw("Reference data is for development sites only.")


def _owners():
	"""The reference owners where they exist, else the site's own sales team, so
	leads and tasks land in real My Day pages."""
	from ob_projects.api.meta import team_members

	if all(frappe.db.exists("User", user) for user in OWNERS):
		return OWNERS
	sales = set(frappe.get_all("Has Role", {"role": ["in", ["Sales User", "Sales Manager"]], "parenttype": "User"}, pluck="parent"))
	team = sorted(person["user"] for person in team_members() if person["user"] in sales)
	if not team:
		frappe.throw("No sales user with an Employee record to own the reference data.")
	return team[: len(OWNERS)]


def _make_lead(rng, serial, channel, campaign, offers, outcome, owners):
	danish = channel == "ABM"
	first = rng.choice(DANISH_FIRST if danish else FIRST_NAMES)
	last = rng.choice(DANISH_LAST if danish else LAST_NAMES)
	org = f"{rng.choice(ORG_PREFIX)} {rng.choice(ORG_SUFFIX)}"
	if danish:
		org = f"{last} {rng.choice(['Industri', 'Maskinfabrik', 'Handel'])} ApS"
	slug = frappe.scrub(org).replace("_", "")
	offer = rng.choice(offers) if offers else None

	values = {
		"doctype": "CRM Lead",
		"first_name": first,
		"last_name": last,
		"email": f"{_ascii(first)}.{_ascii(last)}{serial}@example.com",
		"mobile_no": f"+91 90000 {serial:05d}",
		"organization": org,
		"website": f"https://{slug}.example.com",
		"job_title": rng.choice(JOB_TITLES),
		"industry": "Manufacturing" if danish else rng.choice(INDUSTRIES),
		"no_of_employees": rng.choice(EMPLOYEES),
		"territory": "Denmark" if danish else rng.choice(TERRITORIES[:-1]),
		"lead_owner": rng.choice(owners),
		"source": channel,
		"offer": offer,
		"campaign": campaign,
	}
	values.update(_touch(rng, channel, campaign, offer))
	if rng.random() < 0.25:
		values["heard_about_us"] = rng.choice(HEARD)
	if not offer:
		values["lead_temperature"] = {"cold": "Cold", "outbound": "Cold", "warm": "Warm"}.get(
			_profile_of(channel), "Warm"
		)
	if outcome in ("connected", "nurture"):
		values["lead_temperature"] = rng.choice(["Warm", "Warm", "Hot"])
	if outcome == "qualified":
		values["lead_temperature"] = "Hot"

	lead = frappe.get_doc(values).insert(ignore_permissions=True)

	if outcome == "qualified":
		if not lead.icp_fit:
			lead.icp_fit = "B - Good"
		lead.status = "Connected"
		lead.save(ignore_permissions=True)
	elif outcome != "new":
		lead.status = LEAD_PATHS[outcome][-1]
		if outcome == "disqualified":
			lead.lost_reason = rng.choice(DISQUALIFY_REASONS)
			if lead.lost_reason == "Not ICP":
				lead.icp_fit = "X - Not ICP"
		lead.save(ignore_permissions=True)
	return lead


def _profile_of(channel):
	for plan_channel, _count, profile, *_ in LEAD_PLAN:
		if plan_channel == channel:
			return profile


def _touch(rng, channel, campaign, offer):
	campaign_row = next((c for c in CAMPAIGNS if c[0] == campaign), None)
	utm_source, utm_medium = (campaign_row[5], campaign_row[6]) if campaign_row else (None, None)
	if channel == "Website - Search":
		utm_source, utm_medium = "google", "organic"
	if not utm_source:
		return {}

	page = rng.choice(["erpnext-implementation", "erp-for-manufacturing", "tally-to-erpnext", "pricing"])
	touch = {
		"utm_source": utm_source,
		"utm_medium": utm_medium,
		"utm_campaign": frappe.scrub(campaign).replace("_", "-") if campaign else None,
		"utm_content": rng.choice(marketing.YOUTUBE_TAGS)
		if channel == "YouTube"
		else (frappe.scrub(offer).replace("_", "-") if offer else None),
		"landing_page": f"https://onebook.app/{page}",
		"referrer": {"google": "https://www.google.com/", "youtube": "https://www.youtube.com/"}.get(utm_source),
	}
	click_id = frappe.generate_hash(length=16)
	if utm_source == "google" and utm_medium == "cpc":
		touch["gclid"] = f"demo-{click_id}"
	elif utm_source == "facebook":
		touch["fbclid"] = f"demo-{click_id}"
	elif utm_source == "linkedin":
		touch["li_fat_id"] = f"demo-{click_id}"
	if rng.random() < 0.3:
		touch.update(
			{
				"first_touch_source": "youtube",
				"first_touch_medium": "organic",
				"first_touch_campaign": "youtube-erpnext-for-manufacturers",
				"first_touch_landing_page": "https://onebook.app/videos",
			}
		)
	return touch


def _make_deal(rng, lead, lead_created):
	from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

	value = {
		"implementation_fee": rng.choice([150000, 250000, 350000, 500000, 750000, 1200000]),
		"hosting_mrr": rng.choice([8000, 12000, 18000, 25000, 40000]),
		"support_amc": rng.choice([0, 0, 36000, 60000]),
	}
	# Sites with CRM forecasting on refuse a deal without these, from its first insert.
	value["expected_deal_value"] = value["implementation_fee"] + 12 * value["hosting_mrr"] + value["support_amc"]
	value["expected_closure_date"] = add_days(today(), rng.randint(10, 60))
	deal = frappe.get_doc("CRM Deal", convert_to_deal(lead.name, deal=value))
	outcome = _weighted(rng, DEAL_OUTCOMES)
	if outcome in ("Lost", "Stalled"):
		reached = rng.randint(1, 4)
		path = [*DEAL_LADDER[:reached], outcome]
	else:
		path = DEAL_LADDER[: DEAL_LADDER.index(outcome) + 1]
	deal.status = path[-1]
	deal_start = lead_created + timedelta(days=rng.randint(3, 12))
	if outcome == "Lost":
		deal.lost_reason, deal.competitor = rng.choice(DEAL_LOST)
	deal.save(ignore_permissions=True)

	closed = deal_start + timedelta(days=12 * len(path))
	if outcome in ("Won", "Lost") and closed.date() < getdate(today()):
		frappe.db.set_value("CRM Deal", deal.name, "closed_date", closed.date(), update_modified=False)
	_backdate("CRM Deal", deal.name, deal_start)
	return deal.name, path, deal_start


def _make_task(rng, lead, lead_created):
	due = lead_created + timedelta(days=rng.randint(2, 20))
	task = frappe.get_doc(
		{
			"doctype": "CRM Task",
			"title": rng.choice(TASKS),
			"reference_doctype": "CRM Lead",
			"reference_docname": lead.name,
			"assigned_to": lead.lead_owner,
			"priority": rng.choice(["Low", "Medium", "High"]),
			"status": "Done" if due.date() < getdate(today()) and rng.random() < 0.6 else rng.choice(["Todo", "Backlog"]),
			"due_date": due,
		}
	).insert(ignore_permissions=True)
	_backdate("CRM Task", task.name, lead_created)
	return task.name


def _make_note(rng, deal):
	note = frappe.get_doc(
		{
			"doctype": "FCRM Note",
			"title": "Discovery notes",
			"content": rng.choice(
				[
					"<p>Runs Tally for accounts and Excel for inventory. Month-end close takes 9 days.</p>",
					"<p>Two plants, one warehouse. Wants batch tracking and GST e-invoicing.</p>",
					"<p>Evaluated Zoho last year; stalled on manufacturing BOMs.</p>",
				]
			),
			"reference_doctype": "CRM Deal",
			"reference_docname": deal,
		}
	).insert(ignore_permissions=True)
	return note.name


def _rewrite_log(doctype, status_doctype, name, path, start, rng):
	"""Replace the log the seed's own saves wrote with a believable history."""
	frappe.db.delete("CRM Status Change Log", {"parent": name, "parenttype": doctype})
	moments = [start]
	for _ in path[1:]:
		moments.append(min(moments[-1] + timedelta(days=rng.randint(1, 9), hours=rng.randint(1, 8)), datetime.now()))
	for idx, status in enumerate(path):
		next_status = path[idx + 1] if idx + 1 < len(path) else ""
		to_date = moments[idx + 1] if next_status else None
		row = frappe.get_doc(
			{
				"doctype": "CRM Status Change Log",
				"parent": name,
				"parenttype": doctype,
				"parentfield": "status_change_log",
				"idx": idx + 1,
				"from": status,
				"from_type": frappe.db.get_value(status_doctype, status, "type") or "",
				"from_date": moments[idx],
				"to": next_status,
				"to_type": frappe.db.get_value(status_doctype, next_status, "type") if next_status else "",
				"to_date": to_date,
				"duration": (to_date - moments[idx]).total_seconds() if to_date else None,
				"log_owner": "Administrator",
			}
		)
		row.db_insert()


def _ascii(text):
	return frappe.scrub(text).replace("ø", "o").replace("æ", "ae").replace("å", "a")


def _backdate(doctype, name, moment):
	frappe.db.set_value(doctype, name, {"creation": moment, "modified": moment}, update_modified=False)


def _random_moment(rng, start, end):
	start_dt = datetime.combine(getdate(start), datetime.min.time())
	span = (getdate(end) - getdate(start)).days
	return start_dt + timedelta(days=rng.randint(0, span), hours=rng.randint(9, 18), minutes=rng.randint(0, 59))


def _weighted(rng, weights):
	return rng.choices(list(weights), weights=list(weights.values()))[0]
