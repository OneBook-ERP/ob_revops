"""WhatsApp in a lead's or deal's Activity feed, next to its calls and emails.

CRM's Activity tab lists versions, emails, comments, notes and calls; WhatsApp it
keeps in a tab of its own. This replaces `crm.api.activities.get_activities`
(hooks: override_whitelisted_methods) with CRM's own result plus the chat,
grouped into bursts: messages less than half an hour apart are one entry, so a
busy chat doesn't bury the rest of the history. Clicking an entry opens the
WhatsApp tab, where every message is.

Messages come from onechat's CRM bridge, the same list its WhatsApp tab shows
(rendered templates, the contact's name, a deal's lead's chat too). Without
onechat, or when the chat can't be read, the feed is CRM's alone.
"""

import frappe
from frappe import _
from frappe.utils import get_datetime

from crm.api.activities import get_activities as crm_get_activities

BURST_GAP_MINUTES = 30
PREVIEW_CHARS = 160
MEDIA_LABELS = {"image": "Image", "video": "Video", "audio": "Voice message", "document": "Document", "sticker": "Sticker"}


@frappe.whitelist()
def get_activities(name: str):
	activities, calls, notes, tasks, attachments = crm_get_activities(name)
	doctype = "CRM Deal" if frappe.db.exists("CRM Deal", name) else "CRM Lead"
	chat = bursts(messages(doctype, name), is_lead=doctype == "CRM Lead")
	if chat:
		activities = sorted([*activities, *chat], key=lambda a: get_datetime(a["creation"]), reverse=True)
	return activities, calls, notes, tasks, attachments


def messages(doctype, name):
	if not installed():
		return []
	try:
		return onechat_messages(doctype, name) or []
	except (frappe.PermissionError, frappe.DoesNotExistError, frappe.ValidationError):
		# No WhatsApp role, or the chat isn't connected: the rest of the feed still shows.
		frappe.clear_last_message()
		return []


def installed():
	return "onechat" in frappe.get_installed_apps()


def onechat_messages(doctype, name):
	from onechat.integrations.crm_bridge import get_whatsapp_messages

	return get_whatsapp_messages(doctype, name)


def bursts(rows, is_lead):
	groups, last = [], None
	for row in sorted(rows, key=lambda r: get_datetime(r.creation)):
		created = get_datetime(row.creation)
		if last is None or (created - last).total_seconds() > BURST_GAP_MINUTES * 60:
			groups.append([])
		groups[-1].append(row)
		last = created
	return [_activity(group, is_lead) for group in groups]


def _activity(group, is_lead):
	first, latest = group[0], group[-1]
	sent = sum(1 for row in group if row.type == "Outgoing")
	return {
		"name": f"whatsapp-{first.name}",
		"activity_type": "whatsapp",
		"creation": latest.creation,
		"is_lead": is_lead,
		"data": {
			"count": len(group),
			"sent": sent,
			"received": len(group) - sent,
			"started": first.creation,
			"preview": _preview(latest),
			"preview_from": latest.get("from_name") or "",
			"status": latest.status if latest.type == "Outgoing" else None,
			"failed": any((row.status or "").lower() == "failed" for row in group if row.type == "Outgoing"),
		},
	}


def _preview(row):
	text = row.template if row.message_type == "Template" and row.get("template") else row.message
	text = frappe.utils.strip_html(text or "").strip()
	if not text:
		text = _(MEDIA_LABELS.get(row.content_type, "Message"))
	return text[:PREVIEW_CHARS]
