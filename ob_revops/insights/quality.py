"""5.6 Data quality: the gaps that make every other number less trustworthy."""

from ob_revops.insights.data import Reader
from ob_revops.insights.stats import group_by, ratio
from ob_revops.marketing.touch import normalise_email, normalise_mobile

SAMPLE_SIZE = 25
UNKNOWN_GROUP = "Unknown"
INBOUND_GROUPS = ("Inbound - Organic", "Inbound - Paid")


class Quality:
	def __init__(self, scope):
		self.scope = scope
		self.reader = Reader(scope)

	def build(self):
		leads = self.reader.leads(
			["name", "lead_name", "first_name", "source", "offer", "icp_fit", "lead_owner", "email", "mobile_no", "status"]
		)
		groups, _paid = self.reader.source_groups()
		self.total = len(leads)

		def group_of(lead):
			return groups.get(lead.source, UNKNOWN_GROUP) if lead.source else UNKNOWN_GROUP

		return {
			"total": self.total,
			"unattributed": self._share([lead for lead in leads if group_of(lead) == UNKNOWN_GROUP]),
			"missing_icp_fit": self._share([lead for lead in leads if not lead.icp_fit]),
			"no_owner": self._share([lead for lead in leads if not lead.lead_owner]),
			"inbound_without_offer": self._share(
				[lead for lead in leads if group_of(lead) in INBOUND_GROUPS and not lead.offer]
			),
			"duplicates": self._duplicates(leads),
		}

	def _share(self, leads):
		return {"count": len(leads), "pct": ratio(len(leads), self.total), "sample": [_card(lead) for lead in leads[:SAMPLE_SIZE]]}

	def _duplicates(self, leads):
		"""Same rule as the import dedupe: last 10 digits of the mobile, lower-cased email."""
		by_mobile = _repeated(leads, lambda lead: _mobile_key(lead.mobile_no))
		by_email = _repeated(leads, lambda lead: normalise_email(lead.email) or None)
		involved = {lead.name for group in [*by_mobile.values(), *by_email.values()] for lead in group}
		groups = [
			{"match": "mobile", "key": key, "leads": [_card(lead) for lead in items]} for key, items in by_mobile.items()
		] + [{"match": "email", "key": key, "leads": [_card(lead) for lead in items]} for key, items in by_email.items()]
		return {
			"mobile_groups": len(by_mobile),
			"email_groups": len(by_email),
			"leads": len(involved),
			"pct": ratio(len(involved), self.total),
			"groups": groups[:SAMPLE_SIZE],
		}


def _repeated(leads, key):
	grouped = group_by(leads, key)
	return {k: items for k, items in grouped.items() if k and len(items) > 1}


def _mobile_key(number):
	digits = normalise_mobile(number)
	return digits if len(digits) == 10 else None


def _card(lead):
	return {"name": lead.name, "lead_name": lead.lead_name or lead.first_name, "status": lead.status, "owner": lead.lead_owner}
