"""Booked time against capacity, shared by the personal week and the team view."""

import frappe
from frappe.utils import cint, get_datetime, getdate

from ob_projects.api.settings import workday


def capacity_minutes(day):
	"""ob_projects' working day, on its working days (six a week by default; Sunday off)."""
	per_week = cint(frappe.get_cached_doc("OB Projects Settings").get("working_days_per_week")) or 6
	if getdate(day).weekday() >= per_week:
		return 0
	return int(workday()["capacity_hours"] * 60)


def minutes(block):
	return max(0, int((get_datetime(block.to_time) - get_datetime(block.from_time)).total_seconds() // 60))
