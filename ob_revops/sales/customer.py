"""The deal's ERPNext Customer, through CRM's own deal -> Customer bridge.

CRM's bridge (ERPNext CRM Settings) is switched off on our sites and must stay
off on atom, but its pieces work without it: the custom fields it owns
(CRM Deal.erpnext_customer, Customer.crm_deal, Quotation.crm_deal), its lookup
(get_local_customer) and its creator (create_customer_from_deal). The creator
goes through ERPNext's create_customer, which refuses unless ERPNext's own
"Frappe CRM data synchronization" is on; when it is off we make the same
Customer the same way, with ERPNext's contact and address helpers.
"""

import json

import frappe
from frappe import _

from ob_revops.sales.system import as_system


def ensure_customer(deal_name):
	ensure_bridge_fields()
	from crm.fcrm.doctype.erpnext_crm_settings.erpnext_crm_settings import get_local_customer

	existing = get_local_customer(deal_name)
	if existing and frappe.db.exists("Customer", existing):
		return existing
	deal = frappe.get_doc("CRM Deal", deal_name)
	with as_system():
		customer = _create(deal)
	frappe.db.set_value("CRM Deal", deal_name, "erpnext_customer", customer)
	return customer


def ensure_bridge_fields():
	"""The fields CRM's bridge would create when enabled, without enabling it."""
	if frappe.get_meta("CRM Deal").has_field("erpnext_customer") and frappe.get_meta("Quotation").has_field(
		"crm_deal"
	):
		return
	settings = frappe.get_single("ERPNext CRM Settings")
	settings.create_custom_fields_in_frappe_crm()


def _create(deal):
	from crm.fcrm.doctype.erpnext_crm_settings import erpnext_crm_settings as bridge

	settings = frappe.get_single("ERPNext CRM Settings")
	if settings.is_erpnext_in_different_site:
		frappe.throw(_("ERPNext on another site is not supported by the sales cycle."))
	if frappe.db.get_single_value("CRM Settings", "enable_frappe_crm_data_synchronization"):
		return bridge.create_customer_from_deal(deal, settings)
	return _create_like_the_bridge(deal, bridge)


def _create_like_the_bridge(deal, bridge):
	from erpnext.crm.frappe_crm_api import create_address, create_contacts

	contacts = bridge.get_contacts(deal)
	title, customer_type = _title(deal, contacts)
	name = frappe.db.exists("Customer", {"customer_name": title})
	if not name:
		customer = frappe.get_doc(
			doctype="Customer",
			customer_name=title,
			customer_type=customer_type,
			crm_deal=deal.name,
			default_currency=deal.currency or None,
			website=deal.website,
			territory=deal.territory if frappe.db.exists("Territory", deal.territory or "") else None,
			industry=deal.industry if frappe.db.exists("Industry Type", deal.industry or "") else None,
		).insert(ignore_permissions=True)
		name = customer.name
	create_contacts(contacts, name, "Customer", name)
	address = bridge.get_organization_address(deal.organization)
	if address:
		create_address("Customer", name, json.dumps(address))
	return name


def _title(deal, contacts):
	if deal.organization:
		return deal.organization, "Company"
	primary = next((c for c in contacts if c.get("is_primary")), None)
	title = (primary or {}).get("full_name") or deal.lead_name
	if not title:
		frappe.throw(_("Give the deal an organization or a primary contact before making the customer."))
	return title, "Individual"
