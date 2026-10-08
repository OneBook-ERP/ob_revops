"""What a dashboard was asked for: a date window and optional slices."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import add_months, get_first_day, get_last_day, getdate, today

# Foundations owns these roles; a role that does not exist yet simply matches nobody.
MONEY_ROLES = {"Sales Manager", "Marketing Manager", "System Manager"}
DEFAULT_MONTHS = 6


class Scope:
	def __init__(
		self,
		from_date=None,
		to_date=None,
		cohort=None,
		channel=None,
		channel_group=None,
		campaign=None,
		owner=None,
	):
		self.start, self.end = _window(from_date, to_date, cohort)
		self.channel = channel or None
		self.channel_group = channel_group or None
		self.campaign = campaign or None
		self.owner = owner or None
		self.user = frappe.session.user
		self.show_money = bool(MONEY_ROLES & set(frappe.get_roles(self.user)))

	@property
	def until(self):
		"""The first moment after the window, for `< until` on datetimes."""
		return self.end + timedelta(days=1)

	@property
	def days(self):
		return (self.end - self.start).days + 1

	@property
	def sliced(self):
		"""True when the view is narrower than the whole business."""
		return bool(self.channel or self.channel_group or self.campaign or self.owner)

	def sources(self):
		"""The lead sources the channel filters allow, or None for all."""
		if not (self.channel or self.channel_group):
			return None
		if self.channel_group:
			allowed = set(frappe.get_all("CRM Lead Source", {"channel_group": self.channel_group}, pluck="name"))
			return sorted(allowed & {self.channel}) if self.channel else sorted(allowed)
		return [self.channel]

	def months(self):
		"""Every YYYY-MM the window touches, oldest first."""
		keys, cursor = [], get_first_day(self.start)
		while cursor <= self.end:
			keys.append(cursor.strftime("%Y-%m"))
			cursor = add_months(cursor, 1)
		return keys

	def contains(self, value):
		return bool(value) and self.start <= getdate(value) <= self.end

	def as_dict(self):
		return {
			"from_date": str(self.start),
			"to_date": str(self.end),
			"channel": self.channel,
			"channel_group": self.channel_group,
			"campaign": self.campaign,
			"owner": self.owner,
		}


def _window(from_date, to_date, cohort):
	if cohort:
		try:
			first = getdate(f"{cohort}-01")
		except Exception:
			frappe.throw(_("Cohort must look like 2026-07."))
		return first, get_last_day(first)
	end = getdate(to_date) if to_date else getdate(today())
	start = getdate(from_date) if from_date else get_first_day(add_months(end, 1 - DEFAULT_MONTHS))
	if start > end:
		frappe.throw(_("The start date is after the end date."))
	return start, end


def strip_money(row, keys):
	for key in keys:
		row.pop(key, None)
	return row


def month_of(value):
	return getdate(value).strftime("%Y-%m") if value else None


def as_date(value):
	return getdate(value) if value else None

