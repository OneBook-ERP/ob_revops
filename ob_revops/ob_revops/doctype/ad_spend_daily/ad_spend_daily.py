import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

KEY_FIELDS = ("date", "platform", "platform_campaign_id", "ad_group", "ad")


class AdSpendDaily(Document):
	def validate(self):
		from ob_revops.marketing.spend import BASE_CURRENCY, resolve_campaign, to_inr

		for field in KEY_FIELDS[2:]:
			self.set(field, (self.get(field) or "").strip())
		self.currency = self.currency or BASE_CURRENCY
		if self.needs_conversion():
			self.spend_inr = to_inr(self.spend, self.currency, self.date)
		if not self.campaign:
			self.campaign = resolve_campaign(self.platform, self.platform_campaign_id, self.platform_campaign_name)
		self.check_unique()

	def needs_conversion(self):
		"""spend_inr is the INR amount. One given with the row (e.g. what the
		invoice actually charged) is kept; it is recomputed when it is missing or
		when the billed amount, currency or date changes."""
		if not flt(self.spend_inr):
			return True
		if self.is_new():
			return False
		return any(self.has_value_changed(field) for field in ("spend", "currency", "date"))

	def check_unique(self):
		"""One row per day per ad; the key includes blanks, so it is checked here
		rather than with a database unique index."""
		clash = frappe.db.get_value(
			"Ad Spend Daily",
			{**{field: self.get(field) or "" for field in KEY_FIELDS}, "name": ["!=", self.name or ""]},
		)
		if clash:
			frappe.throw(
				_("Spend for this day and ad is already recorded in {0}.").format(clash), frappe.UniqueValidationError
			)
