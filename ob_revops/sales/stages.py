"""The deal stages in order, and moving a deal forward without moving it back."""

import frappe

from ob_revops.defaults import DEAL_STATUSES

PIPELINE = [name for name, status_type, *_ in DEAL_STATUSES if status_type in ("Open", "Ongoing")]


def position(status):
	return PIPELINE.index(status) if status in PIPELINE else None


def advance_to(deal, target):
	"""Move an open deal forward to `target`. Deals already past it, closed or
	parked are left where a person put them."""
	doc = frappe.get_doc("CRM Deal", deal)
	current = position(doc.status)
	if current is None or current >= position(target):
		return False
	doc.status = target
	doc.save(ignore_permissions=True)
	return True


def next_stage(status):
	current = position(status)
	if current is None or current + 1 >= len(PIPELINE):
		return "Won" if status == PIPELINE[-1] else None
	return PIPELINE[current + 1]
