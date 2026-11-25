import frappe
from frappe.model.document import Document


class Booking(Document):
	"""One booked meeting. Its lead, task, My Day blocks and calendar event follow it
	(ob_revops.sales.bookings)."""

	def before_insert(self):
		# The visitor's reschedule/cancel link carries this, nothing else.
		self.manage_token = frappe.generate_hash(length=32)
