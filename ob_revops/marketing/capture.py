"""Leads arriving from outside: onebook.app forms, WhatsApp click-to-chat, event
quick capture, and the platform lead forms (through `create_inbound_lead`).

Every path ends in `create_inbound_lead`, so channel, campaign, offer, touch and
consent are filled the same way whoever sends the lead, and a person we already
have is never created twice — the new interest is noted on their lead instead.
"""

import re
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, cstr, get_datetime, now_datetime, validate_email_address

from ob_revops.marketing import touch as touch_rules

RATE_LIMIT = 10
RATE_WINDOW = 3600
RATE_BUCKETS = ("form", "whatsapp")
PERSON_FIELDS = ("first_name", "last_name", "email", "mobile_no", "organization", "job_title", "website", "heard_about_us")
# A field real visitors never see; bots fill every input they find.
HONEYPOT = "nickname"
DEFAULT_OFFER = "Contact Form"
WHATSAPP_REF = re.compile(r"\bOB-[A-Z0-9]{6}\b")


# --- onebook.app forms -------------------------------------------------------


@frappe.whitelist(allow_guest=True, methods=["POST"])
def submit_lead(**data):
	"""Endpoint for onebook.app forms (see public/js/ob_capture.js)."""
	data.pop("cmd", None)
	return create_from_form(data, ip=frappe.local.request_ip)


def create_from_form(data, ip):
	check_rate(ip, "form")
	if cstr(data.get(HONEYPOT)).strip():
		return {"lead": None, "existing": False}
	person = _person(data)
	offer = _offer(data.get("offer"))
	return create_inbound_lead(
		person,
		last_touch=touch_rules.clean_touch(data.get("touch")),
		first_touch=touch_rules.clean_touch(data.get("first_touch")),
		offer=offer,
		consent=(cint(data.get("consent")), data.get("consent_text")),
		message=data.get("message"),
	)


def _person(data):
	person = {field: cstr(data.get(field)).strip()[:140] for field in PERSON_FIELDS if cstr(data.get(field)).strip()}
	if not person.get("first_name"):
		frappe.throw(_("Tell us your name."))
	if not (person.get("email") or person.get("mobile_no")):
		frappe.throw(_("Leave an email or a mobile number so we can reach you."))
	if person.get("email"):
		person["email"] = touch_rules.normalise_email(person["email"])
		if not validate_email_address(person["email"]):
			frappe.throw(_("That email address doesn't look right."))
	if person.get("mobile_no") and len(touch_rules.normalise_mobile(person["mobile_no"])) < 10:
		frappe.throw(_("That mobile number looks too short."))
	return person


def _offer(offer):
	offer = cstr(offer).strip()
	if not offer:
		return None
	name = frappe.db.get_value("Lead Offer", {"name": offer, "disabled": 0})
	if not name:
		frappe.throw(_("Unknown offer {0}.").format(offer))
	return name


# --- the one way a lead from outside is made ---------------------------------


def create_inbound_lead(
	person,
	last_touch=None,
	first_touch=None,
	offer=None,
	source=None,
	campaign=None,
	consent=(0, None),
	message=None,
	extra=None,
):
	"""Create the lead, or note the new interest on the lead we already have.

	Channel and campaign come from the first touch (how they found us), falling
	back to the last; utm_* and click ids keep the last touch (what converted).
	"""
	last_touch = last_touch or {}
	first_touch = first_touch or last_touch
	existing = touch_rules.find_leads(person.get("email"), person.get("mobile_no"))
	campaign = campaign or touch_rules.resolve_campaign(first_touch.get("utm_campaign")) or touch_rules.resolve_campaign(
		last_touch.get("utm_campaign")
	)
	offer = offer or (campaign and frappe.db.get_value("UTM Campaign", campaign, "offer")) or DEFAULT_OFFER

	if existing:
		_note_return(existing[0], offer, last_touch, message)
		return {"lead": existing[0], "existing": True}

	given, wording = consent
	values = {
		"doctype": "CRM Lead",
		**person,
		**{field: last_touch.get(field) for field in touch_rules.TOUCH_FIELDS if last_touch.get(field)},
		"source": source or touch_rules.channel_for(first_touch),
		"campaign": campaign,
		"offer": offer,
		"first_touch_on": _when(first_touch.get("at")),
		"first_touch_source": touch_rules.touch_label(first_touch),
		"first_touch_medium": first_touch.get("utm_medium"),
		"first_touch_campaign": first_touch.get("utm_campaign"),
		"first_touch_landing_page": first_touch.get("landing_page"),
		"marketing_consent": 1 if given else 0,
		"consent_on": now_datetime() if given else None,
		"consent_text": cstr(wording)[:1000] if given else None,
		**(extra or {}),
	}
	lead = frappe.get_doc(values).insert(ignore_permissions=True)
	if message:
		lead.add_comment("Comment", _("Message from the form: {0}").format(frappe.utils.escape_html(cstr(message)[:2000])))
	return {"lead": lead.name, "existing": False}


def _note_return(lead_name, offer, last_touch, message):
	parts = [_("Came back through {0}").format(offer)]
	if last_touch.get("utm_campaign") or last_touch.get("utm_source"):
		parts.append(f"({last_touch.get('utm_source') or ''} / {last_touch.get('utm_campaign') or ''})")
	if message:
		parts.append(": " + cstr(message)[:2000])
	frappe.get_doc("CRM Lead", lead_name).add_comment("Comment", frappe.utils.escape_html(" ".join(parts)))


def _when(value):
	if not value:
		return now_datetime()
	try:
		moment = get_datetime(value.replace("Z", "+00:00") if isinstance(value, str) else value)
	except Exception:
		return now_datetime()
	if moment.tzinfo:
		# The browser sends UTC; the database stores system time.
		from zoneinfo import ZoneInfo

		moment = moment.astimezone(ZoneInfo(frappe.utils.get_system_timezone())).replace(tzinfo=None)
	return moment


# --- rate limit --------------------------------------------------------------


def check_rate(ip, bucket):
	"""Per address and endpoint. Frappe's rate_limit keys on form_dict.cmd, which
	the v2 API never sets, so every endpoint would share one counter."""
	key = _rate_key(ip, bucket)
	count = frappe.cache.incrby(key, 1)
	if count == 1:
		frappe.cache.expire(key, RATE_WINDOW)
	if count > RATE_LIMIT:
		frappe.throw(_("Too many submissions from your network. Please try again later."), frappe.RateLimitExceededError)


def reset_rate_limit(ip):
	for bucket in RATE_BUCKETS:
		frappe.cache.delete(_rate_key(ip, bucket))


def _rate_key(ip, bucket):
	return frappe.cache.make_key(f"ob_revops:capture:{bucket}:{ip or 'unknown'}")


# --- WhatsApp click-to-chat --------------------------------------------------


@frappe.whitelist(allow_guest=True, methods=["POST"])
def whatsapp_click(**data):
	"""The snippet calls this when a visitor clicks a WhatsApp button, then opens the
	returned wa.me link. The reference in the prefilled text ties the chat that
	follows back to this visit's touch data."""
	data.pop("cmd", None)
	return record_whatsapp_click(data, ip=frappe.local.request_ip)


def record_whatsapp_click(data, ip):
	check_rate(ip, "whatsapp")
	ref = "OB-" + frappe.generate_hash(length=6).upper()
	frappe.get_doc(
		{
			"doctype": "WhatsApp Click",
			"ref": ref,
			"touch": frappe.as_json(touch_rules.clean_touch(data.get("touch"))),
			"page": cstr(data.get("page"))[:500],
		}
	).insert(ignore_permissions=True)
	number = re.sub(r"\D", "", cstr(frappe.db.get_single_value("FCRM Settings", "whatsapp_number")))
	text = _("Hi OneBook, I'd like to know more. (Ref: {0})").format(ref)
	return {"ref": ref, "url": f"https://wa.me/{number}?text={quote(text)}"}


def lead_from_whatsapp(phone, text, profile_name=None):
	"""The lead for a WhatsApp conversation: the existing one for this number, or a
	new WhatsApp lead carrying the touch data of the click that opened the chat."""
	match = WHATSAPP_REF.search(cstr(text))
	click = frappe.db.get_value("WhatsApp Click", match.group(0), ["name", "touch", "page"], as_dict=True) if match else None
	last_touch = touch_rules.clean_touch(click.touch) if click else {}
	if click and click.page and not last_touch.get("landing_page"):
		last_touch["landing_page"] = click.page
	result = create_inbound_lead(
		{"first_name": cstr(profile_name).strip() or "WhatsApp", "mobile_no": cstr(phone)},
		last_touch=last_touch,
		offer="WhatsApp Chat",
		source="WhatsApp",
	)
	if click:
		frappe.db.set_value("WhatsApp Click", click.name, "lead", result["lead"])
	return result["lead"]


def whatsapp_message_after_insert(doc, method=None):
	"""Hooked on frappe_whatsapp's WhatsApp Message: an incoming chat from a number
	CRM doesn't know becomes a lead."""
	if doc.get("type") != "Incoming" or doc.get("reference_name"):
		return
	lead = lead_from_whatsapp(doc.get("from"), doc.get("message"), doc.get("profile_name"))
	frappe.db.set_value(doc.doctype, doc.name, {"reference_doctype": "CRM Lead", "reference_name": lead})


# --- events ------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def event_capture(first_name, mobile_no=None, email=None, last_name=None, organization=None, job_title=None, campaign=None, notes=None, offer=None):
	"""Quick capture at an exhibition or event, from a phone. The person capturing
	owns the lead so the follow-up lands in their My Day."""
	frappe.has_permission("CRM Lead", "create", throw=True)
	person = _person(
		{"first_name": first_name, "last_name": last_name, "email": email, "mobile_no": mobile_no, "organization": organization, "job_title": job_title}
	)
	result = create_inbound_lead(
		person,
		offer=_offer(offer),
		source="Exhibition / Event",
		campaign=campaign or None,
		message=None,
		extra={"lead_owner": frappe.session.user},
	)
	if notes:
		frappe.get_doc(
			{"doctype": "FCRM Note", "title": _("Met at event"), "content": frappe.utils.escape_html(notes), "reference_doctype": "CRM Lead", "reference_docname": result["lead"]}
		).insert(ignore_permissions=True)
	return result


@frappe.whitelist()
def event_campaigns():
	"""Campaigns an event capture can be filed under: live or planned event campaigns first."""
	return frappe.get_all(
		"UTM Campaign",
		filters={"campaign_status": ["in", ["Live", "Planned"]]},
		fields=["name", "channel", "campaign_status"],
		order_by="campaign_status asc, modified desc",
		limit=50,
	)


# --- Meta lead forms (CRM's own sync) ----------------------------------------


def fill_from_lead_form(doc, method=None):
	"""CRM's Facebook sync knows only the form. The form carries our campaign and
	offer, so a synced lead lands in the right campaign without forking the sync."""
	form_id = doc.get("facebook_form_id")
	if not form_id or not doc.is_new():
		return
	form = frappe.db.get_value("Facebook Lead Form", form_id, ["campaign", "offer"], as_dict=True)
	if not form:
		return
	if form.campaign and not doc.get("campaign"):
		doc.campaign = form.campaign
	# rules.normalise_source has already set the generic "Meta Lead Form".
	if form.offer and doc.get("offer") in (None, "", "Meta Lead Form"):
		doc.offer = form.offer
