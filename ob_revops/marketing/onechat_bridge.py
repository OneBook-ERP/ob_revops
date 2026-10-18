"""onechat owns WhatsApp (inbox, templates, chat links, broadcasts); this connects
it to the RevOps model without onechat knowing about ob_revops.

- A chat that opened from a tracked chat link carries that link's campaign and
  offer onto its lead, the same four-layer attribution every other lead has.
- A WhatsApp message on a lead raises CRM's own "prospect replied / emailed" events,
  which CRM wires only for frappe_whatsapp, so nurture flows stop on a reply.
- On a win, the deal's chats are linked to the customer the hand-off made, so
  onechat's own win hand-off finds a customer and doesn't create a second one.

Every hook is inert on a site without onechat.
"""

import frappe

from ob_revops.marketing import touch as touch_rules

MESSAGE = "OneChat Message"
LINK = "OneChat Chat Link"
WHATSAPP_SOURCE = "WhatsApp"
WHATSAPP_OFFER = "WhatsApp Chat"


def message_on_update(doc, method=None):
	"""OneChat Message on_update: once it is filed against a lead or deal."""
	if not (doc.get("reference_name") and doc.has_value_changed("reference_name")):
		return
	from crm.automation.events import on_whatsapp_message

	on_whatsapp_message(doc)
	if doc.reference_doctype == "CRM Lead" and doc.get("type") == "Incoming" and doc.get("chat_link"):
		attribute(doc.reference_name, doc.chat_link)


def lead_before_insert(doc, method=None):
	"""A lead onechat creates from a chat: attribute it to the link the chat opened from."""
	if doc.get("source") != WHATSAPP_SOURCE or doc.get("campaign") or not doc.get("mobile_no"):
		return
	link = chat_link_for(doc.mobile_no)
	values = link_attribution(link) if link else {}
	doc.campaign = values.get("campaign")
	doc.offer = doc.get("offer") or values.get("offer") or WHATSAPP_OFFER


def attribute(lead, link):
	current = frappe.db.get_value("CRM Lead", lead, ["campaign", "offer"], as_dict=True)
	values = link_attribution(link)
	missing = {field: value for field, value in values.items() if value and not current.get(field)}
	if missing:
		frappe.db.set_value("CRM Lead", lead, missing)


def link_attribution(link):
	if not frappe.get_meta(LINK).has_field("campaign"):
		return {}
	return frappe.db.get_value(LINK, link, ["campaign", "offer"], as_dict=True) or {}


def chat_link_for(mobile):
	"""The chat link of this number's latest incoming message that came through one."""
	digits = touch_rules.normalise_mobile(mobile)
	if len(digits) < 10 or not frappe.db.exists("DocType", MESSAGE):
		return None
	rows = frappe.get_all(
		MESSAGE,
		filters={"type": "Incoming", "chat_link": ["is", "set"], "from": ["like", f"%{digits}"]},
		pluck="chat_link",
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


def link_chats_to_customer(deal, customer):
	"""Called by the win hand-off after it made or found the deal's customer."""
	if "onechat" not in frappe.get_installed_apps():
		return
	from onechat.integrations import links

	if not links.owner("Customer"):
		return
	for contact in links.contacts_for("CRM Deal", deal):
		links.add(contact, "Customer", customer, main=True)
