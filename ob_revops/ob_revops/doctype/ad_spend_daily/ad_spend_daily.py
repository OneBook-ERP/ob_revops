import frappe
from frappe import _
from frappe.model.document import Document

KEY_FIELDS = ("date", "platform", "platform_campaign_id", "ad_group", "ad")


class AdSpendDaily(Document):
	def validate(self):
		from ob_revops.marketing.spend import BASE_CURRENCY, resolve_campaign, to_inr

		for field in KEY_FIELDS[2:]:
			self.set(field, (self.get(field) or "").strip())
		self.currency = self.currency or BASE_CURRENCY
		self.spend_inr = to_inr(self.spend, self.currency, self.date)
		if not self.campaign:
			self.campaign = resolve_campaign(self.platform, self.platform_campaign_id, self.platform_campaign_name)
		self.check_unique()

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
