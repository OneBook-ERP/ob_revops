"""Leads arriving from outside: onebook.app forms and the platform lead forms
(through `create_inbound_lead`). CRM's own forms are `web_forms`; WhatsApp chats
are onechat's, attributed by `onechat_bridge`.

Every path ends in `create_inbound_lead`, so channel, campaign, offer, touch and
consent are filled the same way whoever sends the lead, and a person we already
have is never created twice — the new interest is noted on their lead instead.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, get_datetime, now_datetime, validate_email_address

from ob_revops import defaults
from ob_revops.marketing import touch as touch_rules

RATE_LIMIT = 10
RATE_WINDOW = 3600
RATE_BUCKETS = ("form", "followup")
FOLLOWUP_WINDOW = 3600
FOLLOWUP_FIELDS = ("custom_company_size_meta", "custom_current_system", "industry")
PERSON_FIELDS = ("first_name", "last_name", "email", "mobile_no", "organization", "job_title", "website", "heard_about_us")
# Lead fields the site may set; atom's own custom_* are taken only where the site has them.
FORM_DETAILS = (
	"custom_lead_type",
	"custom_form_type",
	"custom_cta",
	"custom_company_size_meta",
	"custom_current_system",
	"industry",
	"fbc",
	"fbp",
)
# A field real visitors never see; bots fill every input they find.
HONEYPOT = "nickname"
DEFAULT_OFFER = "Contact Form"


# --- onebook.app forms -------------------------------------------------------


@frappe.whitelist(allow_guest=True, methods=["POST"])
def submit_lead(**data):
	"""Endpoint for onebook.app forms (see public/js/ob_capture.js). The answer is the
	same whether or not we already know the person, so the form can't be used to
	look up who is a lead. `followup` lets a multi-step form add its later answers
	with `add_followup`."""
	data.pop("cmd", None)
	result = create_from_form(data, ip=frappe.local.request_ip)
	return {"received": True, "followup": make_followup_token(result.get("lead"))}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def add_followup(token, message=None, **details):
	"""A multi-step form's later answers: noted on the lead, and the ICP inputs filled
	where still empty. One use per token; the answer never says whether it matched."""
	check_rate(frappe.local.request_ip, "followup")
	key = _followup_key(token)
	lead = frappe.cache.get_value(key)
	frappe.cache.delete_value(key)
	if lead and frappe.db.exists("CRM Lead", lead):
		fill_followup(lead, message, details)
	return {"received": True}


def make_followup_token(lead):
	"""Issued for every submission, matched or not, so the answer looks the same."""
	token = frappe.generate_hash(length=32)
	if lead:
		frappe.cache.set_value(_followup_key(token), lead, expires_in_sec=FOLLOWUP_WINDOW)
	return token


def fill_followup(lead, message, details):
	"""Saved, not db_set, so the ICP fit rules see the new inputs."""
	doc = frappe.get_doc("CRM Lead", lead)
	empty = {field: value for field, value in form_details(details, FOLLOWUP_FIELDS).items() if _unanswered(doc, field)}
	if empty:
		doc.update(empty)
		doc.save(ignore_permissions=True)
	if cstr(message).strip():
		doc.add_comment(
			"Comment", _("Form follow-up: {0}").format(frappe.utils.escape_html(cstr(message)[:4000]))
		)


def _unanswered(doc, fieldname):
	"""Frappe gives a select without a default its first option, so every lead starts
	at "1-10" staff; that is no answer."""
	field = doc.meta.get_field(fieldname)
	if field.fieldtype == "Select" and not field.default:
		return doc.get(fieldname) in (None, "", (field.options or "").split("\n")[0])
	return not doc.get(fieldname)


def _followup_key(token):
	# set_value and get_value add the site prefix themselves.
	return f"ob_revops:capture:followup:{cstr(token)[:64]}"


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
		extra=form_details(data),
	)


def form_details(data, fields=FORM_DETAILS):
	"""The site's answers as CRM values. A value CRM can't hold (a select option or a
	linked record it doesn't have) is dropped, not refused: the lead still gets in."""
	meta = frappe.get_meta("CRM Lead")
	details = {}
	for fieldname in fields:
		field, value = meta.get_field(fieldname), cstr(data.get(fieldname)).strip()[:140]
		if fieldname == "industry":
			value = defaults.WEBSITE_INDUSTRY_MAP.get(value, value)
		if field and value and _fits(field, value):
			details[fieldname] = value
	band = defaults.WEBSITE_TEAM_SIZE_MAP.get(cstr(data.get("custom_company_size_meta")).strip())
	if band:
		details["no_of_employees"] = band
	return details


def _fits(field, value):
	if field.fieldtype == "Select":
		return value in (field.options or "").split("\n")
	if field.fieldtype == "Link":
		return bool(frappe.db.exists(field.options, value))
	return True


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
		"referral_partner": touch_rules.partner_for(first_touch) or touch_rules.partner_for(last_touch),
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
