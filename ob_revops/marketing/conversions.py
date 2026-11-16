"""Offline conversions: tell Google, Meta and LinkedIn which of their leads became
qualified, reached a demo, or bought — so their bidding optimises for customers,
not form fills.

Nothing is sent for a person who did not tick the consent box (DPDP): the gate is
`marketing_consent` on the lead or any of its deals (`has_consent`), checked when
the row is queued and again when it is sent.
Each (record, platform, event) is sent once; RevOps Conversion Event is the ledger.
"""

import hashlib

import frappe
from frappe.utils import cint, cstr, flt, get_datetime, now_datetime

from ob_revops.marketing.connectors import google, linkedin, meta
from ob_revops.marketing.touch import normalise_email, normalise_mobile

PLATFORMS = ("Google Ads", "Meta Ads", "LinkedIn Ads")
# "New" is the raw-lead stage: Meta's CRM integration wants every stage of the
# funnel, starting with the lead's arrival.
LEAD_EVENTS = {"New": "New", "Qualified": "Qualified"}
DEAL_EVENTS = {"Demo / Process Audit": "Demo", "Won": "Won"}
MAX_ATTEMPTS = 5
DEFAULT_COUNTRY_CODE = "91"


# --- triggers ----------------------------------------------------------------


def lead_on_update(doc, method=None):
	if doc.has_value_changed("status") and doc.status in LEAD_EVENTS:
		queue(doc, LEAD_EVENTS[doc.status])
	# The event campaigns optimise on: frequent enough to train on, unlike Won.
	if doc.has_value_changed("mql") and doc.mql:
		queue(doc, "MQL")


def deal_after_insert(doc, method=None):
	# CRM marks the converted lead Qualified with db_set, which fires no hook; the
	# new deal is the moment the lead qualified.
	if doc.get("lead"):
		queue(doc, "Qualified")


def deal_on_update(doc, method=None):
	if not doc.has_value_changed("status"):
		return
	event = DEAL_EVENTS.get(doc.status)
	if not event and frappe.get_cached_value("CRM Deal Status", doc.status, "type") == "Won":
		event = "Won"
	if event:
		queue(doc, event)


# --- queue and send ----------------------------------------------------------


def queue(doc, event):
	"""Record one event per platform that wants it and can match this person."""
	reference = ("CRM Lead", doc.lead) if doc.doctype == "CRM Deal" and doc.get("lead") else (doc.doctype, doc.name)
	if not has_consent(*reference):
		return []
	person = _person(doc)
	queued = []
	for platform in PLATFORMS:
		integration = _integration(platform)
		if not integration or not mapping(integration).get(event) or not _matchable(platform, person):
			continue
		key = {"reference_doctype": reference[0], "reference_name": reference[1], "platform": platform, "event": event}
		if frappe.db.exists("RevOps Conversion Event", key):
			continue
		row = frappe.get_doc(
			{
				"doctype": "RevOps Conversion Event",
				**key,
				"status": "Queued",
				"happened_at": now_datetime(),
				"value": flt(doc.get("deal_value")) if event == "Won" else 0,
			}
		).insert(ignore_permissions=True)
		frappe.enqueue(send, name=row.name, queue="short", enqueue_after_commit=True, now=frappe.flags.in_test)
		queued.append(row.name)
	return queued


def send(name):
	event = frappe.get_doc("RevOps Conversion Event", name)
	if event.status == "Sent":
		return
	integration = frappe.get_doc("RevOps Integration", event.platform)
	person = _person(frappe.get_doc(event.reference_doctype, event.reference_name))
	target = mapping(integration).get(event.event)
	if not has_consent(event.reference_doctype, event.reference_name):
		event.update({"status": "Skipped", "error": "Consent withdrawn before sending."})
		event.save(ignore_permissions=True)
		return
	test = cint(integration.get("test_mode"))
	event.attempts = cint(event.attempts) + 1
	response = None
	try:
		if event.platform == "Google Ads":
			response = google.upload_conversion(integration, event, target, identity(person, phone_format="e164", include=("gclid",)))
		elif event.platform == "Meta Ads":
			response = meta.send_capi(integration, event, target, identity(person, phone_format="digits", include=("meta_lead_id", "fbc", "fbp")))
		elif not test:
			response = linkedin.send_conversion(integration, event, target, identity(person, include=("li_fat_id",)))
		note = "LinkedIn has no test path; not sent." if test and event.platform == "LinkedIn Ads" else None
		event.update({"status": "Tested" if test else "Sent", "sent_at": now_datetime(), "error": note, "response": _as_text(response)})
	except Exception as error:
		event.update({"status": "Failed", "error": cstr(error)[:2000] or error.__class__.__name__})
	event.save(ignore_permissions=True)


def retry_pending():
	"""Hourly: anything queued or failed that still has attempts left."""
	for name in frappe.get_all(
		"RevOps Conversion Event", filters={"status": ["in", ["Queued", "Failed"]], "attempts": ["<", MAX_ATTEMPTS]}, pluck="name", limit=200
	):
		send(name)


# --- identity ----------------------------------------------------------------


def _person(doc):
	"""Identifiers from the record, filled from its lead when it is a deal."""
	lead = frappe.get_doc("CRM Lead", doc.lead) if doc.doctype == "CRM Deal" and doc.get("lead") else doc
	return {
		"email": lead.get("email") or doc.get("email"),
		"mobile": lead.get("mobile_no") or lead.get("phone"),
		"gclid": doc.get("gclid") or lead.get("gclid"),
		"li_fat_id": doc.get("li_fat_id") or lead.get("li_fat_id"),
		"meta_lead_id": lead.get("facebook_lead_id"),
		"fbc": lead.get("fbc") or fbc_from_click(lead.get("fbclid"), lead.get("creation")),
		"fbp": lead.get("fbp"),
	}


def has_consent(doctype, name):
	"""The lead's consent, or a deal's: consent ticked on the deal after conversion
	counts for the lead it came from. Events of a deal are filed against its lead."""
	if cint(frappe.db.get_value(doctype, name, "marketing_consent")):
		return True
	return doctype == "CRM Lead" and bool(frappe.db.exists("CRM Deal", {"lead": name, "marketing_consent": 1}))


def _as_text(response):
	return cstr(frappe.as_json(response) if isinstance(response, dict | list) else response)[:2000] or None


def fbc_from_click(fbclid, seen_at):
	"""Meta's fbc format, for a lead whose browser cookie wasn't sent: the click id
	stamped with when we saw it (the submission, close to the click)."""
	if not fbclid or not seen_at:
		return None
	return f"fb.1.{int(get_datetime(seen_at).timestamp() * 1000)}.{fbclid}"


def identity(person, phone_format="e164", include=()):
	"""SHA-256 of normalised email and phone, as each platform asks for them."""
	emails = [sha256(normalise_email(person["email"]))] if person.get("email") else []
	phones = []
	digits = normalise_mobile(person.get("mobile"))
	if len(digits) == 10:
		full = DEFAULT_COUNTRY_CODE + digits
		phones = [sha256(("+" + full) if phone_format == "e164" else full)]
	return {"emails": emails, "phones": phones, **{key: person.get(key) for key in include}}


def sha256(text):
	return hashlib.sha256(text.encode()).hexdigest()


def _matchable(platform, person):
	if platform == "Google Ads":
		return bool(person.get("gclid") or person.get("email") or person.get("mobile"))
	if platform == "Meta Ads":
		return bool(person.get("meta_lead_id") or person.get("email") or person.get("mobile"))
	return bool(person.get("li_fat_id") or person.get("email"))


def _integration(platform):
	if not frappe.db.get_value("RevOps Integration", platform, "enabled"):
		return None
	return frappe.get_cached_doc("RevOps Integration", platform)


def mapping(integration):
	"""`conversion_actions` lines "Event = platform id" as a dict."""
	result = {}
	for line in cstr(integration.get("conversion_actions")).splitlines():
		event, sep, target = line.partition("=")
		if sep and event.strip() and target.strip():
			result[event.strip()] = target.strip()
	return result
