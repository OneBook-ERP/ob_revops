"""Records the sales-cycle tests share."""

import frappe


def make_lead(**values):
	return frappe.get_doc(
		{
			"doctype": "CRM Lead",
			"first_name": "Sales",
			"last_name": frappe.generate_hash(length=6),
			"source": "Cold Call",
			**values,
		}
	).insert(ignore_permissions=True)


def make_organization():
	return frappe.get_doc(
		doctype="CRM Organization", organization_name=f"Sales Org {frappe.generate_hash(length=6)}"
	).insert(ignore_permissions=True).name


def make_deal(**values):
	return frappe.get_doc(
		{
			"doctype": "CRM Deal",
			"organization": make_organization(),
			"source": "Cold Call",
			"status": "Meeting to Book",
			"deal_owner": "Administrator",
			**values,
		}
	).insert(ignore_permissions=True)


def move(doc, status, **values):
	doc.reload()
	doc.status = status
	doc.update(values)
	doc.save(ignore_permissions=True)
	return doc


def set_settings(**values):
	for key, value in values.items():
		frappe.db.set_single_value("FCRM Settings", key, value)
	frappe.clear_document_cache("FCRM Settings", "FCRM Settings")


def make_user(prefix, *roles):
	email = f"{prefix}-{frappe.generate_hash(length=6)}@example.com"
	user = frappe.get_doc(doctype="User", email=email, first_name=prefix, send_welcome_email=0).insert(
		ignore_permissions=True
	)
	user.add_roles(*roles)
	return email


def company():
	"""The test site's company with an INR currency, used for proposals."""
	name = frappe.db.get_value("Company", {"default_currency": "INR"}) or frappe.get_all("Company", pluck="name")[0]
	set_settings(sales_company=name)
	return name
