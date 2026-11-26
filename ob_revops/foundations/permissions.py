"""Who sees and edits marketing records, and who sees money.

Rules are written as Custom DocPerm rows. Frappe ignores a doctype's own DocPerms
once any Custom DocPerm exists for it, so the first grant copies them over
(`setup_custom_perms`) — every role keeps what it had. Grants only ever add
rights; a right removed in Role Permissions Manager stays removed unless a rule
here names it.

Money sits on permlevel 1. CRM's `/crm` honours that: its side panel hides a
field the user cannot read (`crm_fields_layout.handle_perm_level_restrictions`),
documents load through `frappe.client.get`, which strips such values, and list
queries drop the column instead of failing (`frappe.database.query`).
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.permissions import setup_custom_perms

MARKETING_ROLES = ("Marketing User", "Marketing Manager")

FULL = ("read", "write", "create", "delete", "report", "export", "share", "print", "email")
EDIT = ("read", "write", "create", "report", "export", "print")
READ = ("read", "report")

MARKETING_ACCESS = {
	"Marketing Manager": FULL,
	"Marketing User": EDIT,
	"Sales Manager": READ,
	"Sales User": READ,
}
# Integrations hold the platform credentials: managers configure them, the rest
# of marketing can see which are on. Password fields never leave the server.
INTEGRATION_ACCESS = {"Marketing Manager": FULL, "Marketing User": READ}
# Sync logs are written by the sync jobs, never by hand.
SYNC_LOG_ACCESS = {"Marketing Manager": ("read", "report", "delete"), "Marketing User": READ, "Sales Manager": READ}

# Partners are recruited and paid by sales; marketing works the referral side.
PARTNER_ACCESS = {"Sales Manager": FULL, "Marketing Manager": EDIT, "Sales User": READ, "Marketing User": READ}

# Sales managers set up what visitors can book; reps read it and work their own bookings.
MEETING_TYPE_ACCESS = {"Sales Manager": FULL, "System Manager": FULL, "Sales User": READ, "Marketing User": READ}
BOOKING_ACCESS = {"Sales Manager": FULL, "Sales User": EDIT}
HOST_HOURS_ACCESS = {"Sales Manager": FULL, "System Manager": FULL, "Sales User": READ}

DOCTYPE_ACCESS = {
	"Lead Offer": MARKETING_ACCESS,
	"UTM Campaign": MARKETING_ACCESS,
	"Ad Spend Daily": MARKETING_ACCESS,
	"Organic Metric Daily": MARKETING_ACCESS,
	"RevOps Integration": INTEGRATION_ACCESS,
	"RevOps Sync Log": SYNC_LOG_ACCESS,
	"Sales Partner": PARTNER_ACCESS,
	"Meeting Type": MEETING_TYPE_ACCESS,
	"Booking": BOOKING_ACCESS,
	"Host Availability": HOST_HOURS_ACCESS,
}
# Booked meetings and host hours are sales records: marketing sees the funnel in
# Insights, not visitors' bookings.
SALES_ONLY_DOCTYPES = ("Booking", "Host Availability")
MARKETING_DOCTYPES = tuple(doctype for doctype in DOCTYPE_ACCESS if doctype not in SALES_ONLY_DOCTYPES)

MONEY_FIELDS = {
	"CRM Deal": ("implementation_fee", "hosting_mrr", "support_amc"),
	"UTM Campaign": ("budget", "target_cpl"),
	"Ad Spend Daily": ("spend", "spend_inr"),
	"Sales Partner": ("commission_rate", "payout_amount"),
}
MONEY_READERS = ("Sales Manager", "Marketing Manager", "System Manager")
# Who types the numbers in: the manager who owns that side of the funnel.
MONEY_WRITERS = {
	"CRM Deal": ("Sales Manager", "System Manager"),
	"UTM Campaign": ("Marketing Manager", "System Manager"),
	"Ad Spend Daily": ("Marketing Manager", "System Manager"),
	"Sales Partner": ("Sales Manager", "System Manager"),
}


def ensure_roles():
	for role in MARKETING_ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def apply_all():
	for doctype, rules in DOCTYPE_ACCESS.items():
		grant(doctype, rules)
	for doctype, fieldnames in MONEY_FIELDS.items():
		hidden = [fieldname for fieldname in fieldnames if hide_money(doctype, fieldname)]
		if hidden:
			grant_money(doctype)


def grant(doctype, rules, permlevel=0):
	"""Give each role at least these rights. False when the doctype is not built yet."""
	if not _exists(doctype):
		return False
	setup_custom_perms(doctype)
	for role, ptypes in rules.items():
		_ensure_rule(doctype, role, permlevel, ptypes)
	frappe.clear_cache(doctype=doctype)
	return True


def grant_money(doctype):
	writers = MONEY_WRITERS.get(doctype, ("System Manager",))
	# Frappe reads a higher level only for roles that can open the record at all.
	grant(doctype, {role: ("read",) for role in MONEY_READERS})
	grant(doctype, {role: ("read", "write") if role in writers else ("read",) for role in MONEY_READERS}, permlevel=1)


def hide_money(doctype, fieldname):
	"""Put a field on permlevel 1. False when the doctype or field is not built yet."""
	if not _exists(doctype):
		return False
	field = frappe.get_meta(doctype).get_field(fieldname)
	if not field:
		return False
	if field.permlevel != 1:
		make_property_setter(doctype, fieldname, "permlevel", 1, "Int", validate_fields_for_doctype=False)
		frappe.clear_cache(doctype=doctype)
	return True


def _ensure_rule(doctype, role, permlevel, ptypes):
	key = {"parent": doctype, "role": role, "permlevel": permlevel, "if_owner": 0}
	name = frappe.db.get_value("Custom DocPerm", key)
	if not name:
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parenttype": "DocType",
				"parentfield": "permissions",
				**key,
				**{ptype: 1 for ptype in ptypes},
			}
		).insert(ignore_permissions=True)
		return
	current = frappe.db.get_value("Custom DocPerm", name, list(ptypes), as_dict=True)
	missing = {ptype: 1 for ptype in ptypes if not current.get(ptype)}
	if missing:
		frappe.db.set_value("Custom DocPerm", name, missing)


def _exists(doctype):
	return bool(frappe.db.exists("DocType", doctype)) and frappe.db.table_exists(doctype)
