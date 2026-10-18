"""What closing a deal sets off.

Won: hosting starts and MRR is frozen, partner commission is worked out, and the
deal is handed to delivery — the ERPNext Customer, an implementation Project in
ob_projects from the template in Settings, and an unsigned Contract. Every step
checks what already exists, so saving a Won deal again, or re-opening and winning
it again, never makes a second customer, project or contract.

A loss books a win-back task through a workflow automation (foundations.flows).
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, flt, today

from ob_revops.marketing.onechat_bridge import link_chats_to_customer
from ob_revops.rules import status_type
from ob_revops.sales.customer import ensure_customer
from ob_revops.sales.proposal import company
from ob_revops.sales.settings import setting
from ob_revops.sales.system import as_system


def before_save(doc, method=None):
	"""CRM Deal validate: the numbers a win freezes. Only on the move to Won, so
	deals won before this app (atom has five) are not changed by a later edit."""
	if status_type("CRM Deal Status", doc.status) != "Won":
		return
	doc.commission_amount = commission(doc)
	if not doc.has_value_changed("status"):
		return
	doc.mrr_at_win = flt(doc.hosting_mrr)
	if not doc.get("hosting_start") and flt(doc.hosting_mrr):
		doc.hosting_start = doc.closed_date or today()
	if doc.get("hosting_start") and not doc.get("renewal_date"):
		doc.renewal_date = add_months(doc.hosting_start, setting("hosting_term_months"))


def after_save(doc, method=None):
	"""CRM Deal on_update, on the move to Won. Earlier wins are left alone; the
	Sales Cycle page's "Retry hand-off" runs it by hand. A loss books its win-back
	task through the "Win back lost deals" workflow automation."""
	if not doc.has_value_changed("status"):
		return
	if status_type("CRM Deal Status", doc.status) == "Won" and not (doc.get("won_project") and doc.get("contract")):
		hand_off(doc.name)


def commission(doc):
	"""What the referral partner earns on this win, on the partner's own payout terms
	(an Enabler's None pays nothing); a partner without terms uses Settings' base."""
	if not doc.get("referral_partner"):
		return 0
	basis = frappe.db.get_value("Sales Partner", doc.referral_partner, "payout_basis") or ""
	if basis == "None":
		return 0
	if basis == "Fixed per Deal":
		return flt(frappe.db.get_value("Sales Partner", doc.referral_partner, "payout_amount"))
	if basis == "% of First-Year Value" or (not basis and setting("commission_base") == "First-Year Value"):
		base = flt(doc.deal_value)
	else:
		base = flt(doc.implementation_fee)
	return flt(base * flt(doc.get("commission_rate")) / 100, 2)


@frappe.whitelist(methods=["POST"])
def retry_hand_off(deal):
	frappe.get_doc("CRM Deal", deal).check_permission("write")
	return hand_off(deal)


def hand_off(deal_name):
	customer = ensure_customer(deal_name)
	deal = frappe.get_doc("CRM Deal", deal_name)
	with as_system():
		project = deal.won_project or _project(deal, customer)
		contract = deal.contract or _contract(deal, customer, project)
	frappe.db.set_value("CRM Deal", deal_name, {"won_project": project, "contract": contract})
	link_chats_to_customer(deal_name, customer)
	return {"customer": customer, "project": project, "contract": contract}


def _project(deal, customer):
	from ob_projects.api.projects import create_project

	project = create_project(
		project_name=_project_name(deal, customer),
		customer=customer,
		project_owner=setting("handoff_project_owner") or deal.deal_owner or None,
		engagement="Client Project",
	)
	template = _template()
	if template:
		_apply_template(frappe.get_doc("Project", project["name"]), template)
	return project["name"]


def _project_name(deal, customer):
	name = _("{0} – Implementation").format(customer)
	# Project names are unique; a customer's second win (an upsell) gets its own.
	return f"{name} ({deal.name})" if frappe.db.exists("Project", {"project_name": name}) else name


def _apply_template(project, template):
	project.project_template = template
	project.company = company() or project.company
	if project.holiday_list or frappe.get_cached_value("Company", project.company, "default_holiday_list"):
		# ERPNext copies a template's tasks on save once the project exists.
		project.save(ignore_permissions=True)
		return
	# Without a holiday list ERPNext refuses to date the tasks; copy them undated
	# by holidays rather than fail the win.
	project.db_set({"project_template": template, "company": project.company})
	for row in frappe.get_doc("Project Template", template).tasks:
		source = frappe.get_doc("Task", row.task)
		start = add_days(today(), source.start or 0)
		frappe.get_doc(
			doctype="Task",
			subject=source.subject,
			project=project.name,
			description=source.description,
			exp_start_date=start,
			exp_end_date=add_days(start, source.duration or 0),
			template_task=source.name,
			priority=source.priority,
		).insert(ignore_permissions=True)


def _template():
	from ob_revops.sales.setup import DEFAULT_TEMPLATE

	chosen = setting("handoff_project_template")
	if chosen and frappe.db.exists("Project Template", chosen):
		return chosen
	return DEFAULT_TEMPLATE if frappe.db.exists("Project Template", DEFAULT_TEMPLATE) else None


def _contract(deal, customer, project):
	start = deal.hosting_start or deal.closed_date or today()
	contract = frappe.get_doc(
		doctype="Contract",
		party_type="Customer",
		party_name=customer,
		start_date=start,
		end_date=deal.renewal_date or add_months(start, setting("hosting_term_months")),
		document_type="Project",
		document_name=project,
		contract_terms=_terms(deal),
	)
	contract.insert(ignore_permissions=True)
	return contract.name


def _terms(deal):
	currency = deal.currency or "INR"
	rows = [
		(_("Implementation fee"), deal.implementation_fee),
		(_("Hosting, per month"), deal.hosting_mrr),
		(_("Support AMC, per year"), deal.support_amc),
	]
	lines = "".join(
		f"<li>{label}: {frappe.format_value(flt(value), {'fieldtype': 'Currency', 'options': currency})}</li>"
		for label, value in rows
		if flt(value)
	)
	proposal = _(" as quoted in {0}").format(deal.proposal_quotation) if deal.get("proposal_quotation") else ""
	return f"<p>{_('OneBook ERPNext implementation and managed hosting')}{proposal}.</p><ul>{lines}</ul>"
