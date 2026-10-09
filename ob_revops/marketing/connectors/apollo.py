"""Apollo (https://api.apollo.io/api/v1, X-Api-Key header): firmographic enrichment,
pushing leads into a sequence, and pulling sequence replies back.

Enrichment asks about the company by its domain, never about the person: it fills
atom's empty firmographics without sending anyone's personal data to Apollo.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, now_datetime

from ob_revops.marketing import http, touch as touch_rules
from ob_revops.marketing.connectors import secret

BASE = "https://api.apollo.io/api/v1"
FREE_MAIL = {"gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "rediffmail.com", "icloud.com", "live.com", "protonmail.com", "googlemail.com"}
ENRICH_BATCH = 100
# Apollo's industry names -> CRM Industry records the ICP rules use.
INDUSTRY_MAP = {
	"machinery": "Manufacturing",
	"mechanical or industrial engineering": "Manufacturing",
	"industrial automation": "Manufacturing",
	"electrical/electronic manufacturing": "Manufacturing",
	"automotive": "Manufacturing",
	"chemicals": "Manufacturing",
	"plastics": "Manufacturing",
	"textiles": "Manufacturing",
	"food production": "Manufacturing",
	"packaging and containers": "Manufacturing",
	"wholesale": "Retail & Wholesale",
	"retail": "Retail & Wholesale",
	"consumer goods": "Retail & Wholesale",
	"import and export": "Retail & Wholesale",
	"logistics and supply chain": "Retail & Wholesale",
	"education management": "Education",
	"higher education": "Education",
	"e-learning": "Education",
}
EMPLOYEE_BANDS = ((10, "1-10"), (50, "11-50"), (200, "51-200"), (500, "201-500"), (1000, "501-1000"))


def headers(integration):
	return {"X-Api-Key": secret(integration, "api_key"), "Content-Type": "application/json", "Cache-Control": "no-cache"}


def integration():
	return frappe.get_doc("RevOps Integration", "Apollo")


# --- enrichment --------------------------------------------------------------


def domain_of(lead):
	website = cstr(lead.get("website")).lower()
	if website:
		host = website.split("//")[-1].split("/")[0]
		return host[4:] if host.startswith("www.") else host
	email = cstr(lead.get("email")).lower()
	domain = email.split("@")[-1] if "@" in email else ""
	return "" if domain in FREE_MAIL else domain


def enrich_lead(lead_name, apollo=None):
	"""Fill a lead's empty company fields from Apollo. Returns the fields filled."""
	apollo = apollo or integration()
	lead = frappe.get_doc("CRM Lead", lead_name)
	domain = domain_of(lead)
	filled = {}
	if domain:
		response = http.request("GET", f"{BASE}/organizations/enrich", params={"domain": domain}, headers=headers(apollo))
		company = response.get("organization") or {}
		candidates = {
			"organization": company.get("name"),
			"website": company.get("website_url"),
			"industry": _industry(company.get("industry")),
			"no_of_employees": _band(company.get("estimated_num_employees")),
			"annual_revenue": flt(company.get("annual_revenue")) or None,
		}
		for field, value in candidates.items():
			# atom's no_of_employees is the form default "1-10" almost everywhere, so
			# that value counts as empty.
			current = lead.get(field)
			if value and (not current or (field == "no_of_employees" and current == "1-10")):
				filled[field] = value
		if company.get("industry") and not candidates["industry"]:
			lead.add_comment("Comment", _("Apollo industry: {0}").format(frappe.utils.escape_html(company["industry"])))
	filled["enriched_on"] = now_datetime()
	lead.db_set(filled)
	return filled


def _industry(name):
	if not name:
		return None
	mapped = INDUSTRY_MAP.get(name.lower())
	if mapped and frappe.db.exists("CRM Industry", mapped):
		return mapped
	return frappe.db.get_value("CRM Industry", {"name": name})


def _band(count):
	count = cint(count)
	if not count:
		return None
	return next((band for limit, band in EMPLOYEE_BANDS if count <= limit), "1000+")


def enrich_recent(apollo, start, end):
	"""Scheduled: leads not enriched yet, newest first."""
	names = frappe.get_all(
		"CRM Lead", filters={"enriched_on": ["is", "not set"]}, order_by="creation desc", limit=ENRICH_BATCH, pluck="name"
	)
	for name in names:
		enrich_lead(name, apollo)
	return len(names)


def enqueue_enrichment(doc, method=None):
	"""New leads are enriched in the background when Apollo is switched on."""
	if frappe.flags.in_import or frappe.flags.in_test:
		return
	if frappe.db.get_value("RevOps Integration", "Apollo", "enabled"):
		frappe.enqueue(enrich_lead, lead_name=doc.name, queue="long", enqueue_after_commit=True)


# --- sequences ---------------------------------------------------------------


@frappe.whitelist()
def list_sequences():
	frappe.has_permission("CRM Lead", "write", throw=True)
	response = http.request("POST", f"{BASE}/emailer_campaigns/search", json={"per_page": 100}, headers=headers(integration()))
	return [{"id": s["id"], "name": s.get("name")} for s in response.get("emailer_campaigns", [])]


@frappe.whitelist(methods=["POST"])
def push_to_sequence(leads, sequence_id):
	"""Create (or reuse) Apollo contacts for the leads and add them to the sequence,
	sending from the integration's Account ID mailbox."""
	frappe.has_permission("CRM Lead", "write", throw=True)
	apollo = integration()
	leads = frappe.parse_json(leads) if isinstance(leads, str) else leads
	contact_ids, skipped = [], []
	for name in leads:
		lead = frappe.get_doc("CRM Lead", name)
		lead.check_permission("read")
		if not lead.email:
			skipped.append(name)
			continue
		contact = http.request(
			"POST",
			f"{BASE}/contacts",
			json={
				"first_name": lead.first_name,
				"last_name": lead.last_name,
				"email": lead.email,
				"organization_name": lead.organization,
				"title": lead.job_title,
				"run_dedupe": True,
			},
			headers=headers(apollo),
		)
		contact_ids.append(contact["contact"]["id"])
	if contact_ids:
		http.request(
			"POST",
			f"{BASE}/emailer_campaigns/{sequence_id}/add_contact_ids",
			json={"emailer_campaign_id": sequence_id, "contact_ids": contact_ids, "send_email_from_email_account_id": apollo.account_id},
			headers=headers(apollo),
		)
	return {"added": len(contact_ids), "skipped": skipped}


def import_replies(apollo, start, end):
	"""Sequence replies: a known person gets warmer and a note; an unknown one
	becomes a Cold Email (Apollo) lead. The message id makes re-reads harmless."""
	from ob_revops.marketing.capture import create_inbound_lead

	count, page = 0, 1
	while True:
		response = http.request(
			"GET",
			f"{BASE}/emailer_messages/search",
			params={"emailer_message_stats[]": "replied", "per_page": 100, "page": page},
			headers=headers(apollo),
		)
		for message in response.get("emailer_messages", []):
			marker = f"apollo-reply:{message['id']}"
			if frappe.db.exists("Comment", {"reference_doctype": "CRM Lead", "content": ["like", f"%{marker}%"]}):
				continue
			email = touch_rules.normalise_email(message.get("to_email"))
			if not email:
				continue
			first, _sep, last = cstr(message.get("to_name")).partition(" ")
			result = create_inbound_lead(
				{"first_name": first or email.split("@")[0], "last_name": last or None, "email": email},
				last_touch={"utm_source": "apollo", "utm_medium": "email", "utm_campaign": message.get("campaign_name")},
				source="Cold Email (Apollo)",
				campaign=touch_rules.resolve_campaign(message.get("campaign_name")),
			)
			lead = frappe.get_doc("CRM Lead", result["lead"])
			if lead.lead_temperature in (None, "", "Cold"):
				lead.db_set("lead_temperature", "Warm")
			lead.add_comment(
				"Comment",
				_("Replied to Apollo sequence {0}").format(frappe.utils.escape_html(cstr(message.get("campaign_name"))))
				+ f" ({marker})",
			)
			count += 1
		pagination = response.get("pagination") or {}
		if page >= cint(pagination.get("total_pages")):
			return count
		page += 1


@frappe.whitelist(methods=["POST"])
def push_campaign_to_sequence(campaign, sequence_id):
	"""Every lead in a campaign (a list import, usually) into an Apollo sequence."""
	leads = frappe.get_list("CRM Lead", filters={"campaign": campaign}, pluck="name", limit=1000)
	return push_to_sequence(leads, sequence_id)
