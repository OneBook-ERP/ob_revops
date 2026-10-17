"""Every read the dashboards make, in one place.

CRM records are read through `frappe.qb.get_query(..., ignore_permissions=False)`,
so CRM's own row rules (org hierarchy, user permissions) decide what each person
counts. Doctypes and fields from other areas may not be installed yet: a missing
table reads as None ("no data yet") and a missing field is simply not selected.
"""

import frappe
from frappe.model import default_fields
from frappe.query_builder import Case
from frappe.query_builder.functions import IfNull, Sum

CLIENT_ONLY_FIELD = "custom_lead_type"
OPEN_TASK_EXCLUDED = ("Done", "Canceled")
# Roles whose time counts as the sales and marketing team's.
TEAM_ROLES = ("Sales User", "Sales Manager", "Marketing User", "Marketing Manager")


def has_table(doctype):
	return bool(frappe.db.exists("DocType", doctype)) and frappe.db.table_exists(doctype)


def has_field(doctype, fieldname):
	return fieldname in default_fields or frappe.get_meta(doctype).has_field(fieldname)


def existing(doctype, fields):
	return [f for f in dict.fromkeys(fields) if has_field(doctype, f)]


class Reader:
	def __init__(self, scope):
		self.scope = scope

	def leads(self, fields, dated=True):
		"""Client leads in scope; partner leads never count toward client numbers."""
		filters = self._slices("lead_owner")
		if dated:
			filters += self._window("creation")
		rows = self._query("CRM Lead", [*fields, CLIENT_ONLY_FIELD], filters)
		return [r for r in rows if r.get(CLIENT_ONLY_FIELD) != "Partner"]

	def deals(self, fields, filters=None):
		"""Deals in the channel, campaign and owner slices; dates are the caller's."""
		return self._query("CRM Deal", fields, self._slices("deal_owner") + (filters or []))

	def deals_of_leads(self, lead_names, fields):
		if not lead_names:
			return []
		return self._query("CRM Deal", [*fields, "lead"], [["lead", "in", list(lead_names)]])

	def leads_by_name(self, names, fields):
		if not names:
			return {}
		rows = self._query("CRM Lead", ["name", *fields], [["name", "in", list(names)]])
		return {r.name: r for r in rows}

	def status_logs(self, parenttype, parents):
		"""Status history of records already read (and so already permitted)."""
		if not parents:
			return []
		log = frappe.qb.DocType("CRM Status Change Log")
		return (
			frappe.qb.from_(log)
			.select(log.parent, log["from"], log.to, log.from_date, log.to_date, log.duration)
			.where((log.parenttype == parenttype) & log.parent.isin(list(parents)))
			.orderby(log.parent)
			.orderby(log.idx)
			.run(as_dict=True)
		)

	def tasks(self, fields, filters):
		filters = list(filters)
		if self.scope.owner:
			filters.append(["assigned_to", "=", self.scope.owner])
		return self._query("CRM Task", fields, filters)

	def referenced_by_open_tasks(self, doctype, names):
		if not names:
			return set()
		rows = self._query(
			"CRM Task",
			["reference_docname"],
			[
				["reference_doctype", "=", doctype],
				["reference_docname", "in", list(names)],
				["status", "not in", list(OPEN_TASK_EXCLUDED)],
			],
		)
		return {r.reference_docname for r in rows}

	def calls(self):
		filters = self._window("creation")
		if self.scope.owner:
			filters.append(["caller", "=", self.scope.owner])
		return self._query("CRM Call Log", ["name", "caller", "receiver", "type", "status"], filters)

	def deal_statuses(self):
		return frappe.get_all(
			"CRM Deal Status", fields=["name", "type", "position", "probability"], order_by="position asc"
		)

	def source_groups(self):
		"""{source: channel group}, with `is_paid` folded in as a set of paid sources."""
		rows = frappe.get_all("CRM Lead Source", fields=["name", "channel_group", "is_paid"])
		return {r.name: r.channel_group or "Unknown" for r in rows}, {r.name for r in rows if r.is_paid}

	def ad_spend(self):
		"""Spend, impressions, clicks and platform leads by (platform, campaign), INR.

		None when the table is not installed or the person may not read it.
		"""
		if not self._readable("Ad Spend Daily"):
			return None
		spend = frappe.qb.DocType("Ad Spend Daily")
		# spend_inr is the marketing area's conversion; a row it has not converted
		# yet still counts when it was billed in rupees.
		inr = (
			Case()
			.when(IfNull(spend.spend_inr, 0) != 0, spend.spend_inr)
			.when(IfNull(spend.currency, "INR") == "INR", spend.spend)
			.else_(0)
		)
		query = (
			frappe.qb.from_(spend)
			.select(
				spend.platform,
				spend.campaign,
				Sum(spend.impressions).as_("impressions"),
				Sum(spend.clicks).as_("clicks"),
				Sum(inr).as_("spend"),
				Sum(spend.platform_leads).as_("platform_leads"),
			)
			.where(spend.date.between(self.scope.start, self.scope.end))
			.groupby(spend.platform, spend.campaign)
		)
		if self.scope.campaign:
			query = query.where(spend.campaign == self.scope.campaign)
		return query.run(as_dict=True)

	def organic(self):
		"""Each metric summed per platform and breakdown (page, query, channel...)."""
		if not self._readable("Organic Metric Daily"):
			return None
		metric = frappe.qb.DocType("Organic Metric Daily")
		return (
			frappe.qb.from_(metric)
			.select(metric.platform, metric.entity_type, metric.metric, Sum(metric.value).as_("value"))
			.where(metric.date.between(self.scope.start, self.scope.end))
			.groupby(metric.platform, metric.entity_type, metric.metric)
			.run(as_dict=True)
		)

	def search_position(self, entity_type):
		"""Search Console's average position, weighted by impressions like Search Console does."""
		value = frappe.db.sql(
			"""select sum(p.value * i.value) / nullif(sum(i.value), 0)
			from `tabOrganic Metric Daily` p
			join `tabOrganic Metric Daily` i on i.platform = p.platform and i.date = p.date
				and i.entity_type = p.entity_type and i.entity = p.entity and i.metric = 'impressions'
			where p.platform = 'Search Console' and p.metric = 'position' and p.entity_type = %s
				and p.date between %s and %s""",
			(entity_type, self.scope.start, self.scope.end),
		)[0][0]
		return round(float(value), 1) if value is not None else None

	def campaigns(self, names):
		if not names:
			return {}
		fields = existing("UTM Campaign", ["name", "channel", "budget", "target_leads", "target_mqls", "target_cpl"])
		rows = frappe.get_all("UTM Campaign", filters={"name": ["in", list(names)]}, fields=fields)
		return {r.name: r for r in rows}

	def time_entries(self, users=None):
		"""My Day blocks in the window. Managers read the team's; others their own."""
		if not has_table("OB Time Entry"):
			return None
		entry = frappe.qb.DocType("OB Time Entry")
		query = (
			frappe.qb.from_(entry)
			.select(entry.user, entry.activity_type, entry.from_time, entry.to_time, entry.timesheet)
			.where(entry.from_time >= self.scope.start)
			.where(entry.from_time < self.scope.until)
		)
		if users is not None:
			if not users:
				return []
			query = query.where(entry.user.isin(list(users)))
		return query.run(as_dict=True)

	def team(self):
		"""People who hold a sales or marketing role, narrowed to the owner filter."""
		has_role = frappe.qb.DocType("Has Role")
		users = (
			frappe.qb.from_(has_role)
			.select(has_role.parent)
			.distinct()
			.where((has_role.parenttype == "User") & has_role.role.isin(list(TEAM_ROLES)))
			.run(pluck=True)
		)
		if self.scope.owner:
			return [u for u in users if u == self.scope.owner]
		return users

	def submitted_time_cost(self, activity_types):
		"""Hours and cost from submitted timesheets, as ob_projects froze them at submit."""
		if not activity_types or not has_table("Timesheet"):
			return None
		sheet, row = frappe.qb.DocType("Timesheet"), frappe.qb.DocType("Timesheet Detail")
		query = (
			frappe.qb.from_(row)
			.join(sheet)
			.on(row.parent == sheet.name)
			.select(Sum(row.hours).as_("hours"), Sum(row.costing_amount).as_("cost"))
			.where(sheet.docstatus == 1)
			.where(row.activity_type.isin(list(activity_types)))
			.where(row.from_time >= self.scope.start)
			.where(row.from_time < self.scope.until)
		)
		if self.scope.owner:
			query = query.where(sheet.user == self.scope.owner)
		result = query.run(as_dict=True)[0]
		return {"hours": result.hours or 0, "cost": result.cost or 0}

	def _query(self, doctype, fields, filters):
		if not has_table(doctype):
			return []
		return frappe.qb.get_query(
			doctype,
			fields=existing(doctype, fields),
			filters=[f for f in filters if has_field(doctype, f[0])],
			ignore_permissions=False,
			user=self.scope.user,
		).run(as_dict=True)

	def _slices(self, owner_field):
		filters = []
		sources = self.scope.sources()
		if sources is not None:
			filters.append(["source", "in", sources or [""]])
		if self.scope.campaign:
			filters.append(["campaign", "=", self.scope.campaign])
		if self.scope.owner:
			filters.append([owner_field, "=", self.scope.owner])
		return filters

	def _window(self, field):
		return [[field, ">=", self.scope.start], [field, "<", self.scope.until]]

	def _readable(self, doctype):
		return has_table(doctype) and frappe.has_permission(doctype, "read", user=self.scope.user)
