import re

import frappe
from frappe import _
from frappe.model.document import Document

SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class MeetingType(Document):
	"""What a visitor can book: length, who hosts it, when, and the page they see."""

	def validate(self):
		self.slug = (self.slug or "").strip()
		if not SLUG.match(self.slug):
			frappe.throw(_("The slug is the public address: lowercase letters, digits and dashes only."))
		users = [row.user for row in self.hosts]
		if len(users) != len(set(users)):
			frappe.throw(_("Each host only once."))
		if self.host_mode == "One person" and len(users) > 1:
			frappe.throw(_("One person mode takes exactly one host."))

	def is_open(self):
		"""Taking bookings: switched on and someone to host them."""
		return bool(self.active) and bool(self.active_hosts())

	def active_hosts(self):
		"""Hosts in list order, without anyone whose account is disabled (they left)."""
		users = [row.user for row in self.hosts]
		enabled = set(frappe.get_all("User", filters={"name": ["in", users or [""]], "enabled": 1}, pluck="name"))
		return [user for user in users if user in enabled]
