"""Team Setup: is everyone in sales and marketing ready for My Day?

My Day books time as ob_projects blocks and submits it as an ERPNext timesheet,
so a person needs an Employee record and the Projects User role on top of CRM's
Sales User. Managers fix roles here in one click; an Employee record carries
payroll and HR details, so it stays a deliberate step in Desk.
"""

import frappe
from frappe import _

from ob_revops.foundations.roles import SALES_MANAGERS, require_role

TEAM_ROLES = ("Sales User", "Sales Manager", "Marketing User", "Marketing Manager")
MY_DAY_ROLES = ("Sales User", "Projects User")


@frappe.whitelist()
def get_team():
	_assert_manager()
	users = frappe.get_all(
		"User",
		filters={"enabled": 1, "name": ["in", _team_members() or [""]]},
		fields=["name", "full_name", "user_image"],
		order_by="full_name asc",
	)
	names = [user.name for user in users]
	employees = dict(
		frappe.get_all(
			"Employee",
			filters={"user_id": ["in", names or [""]], "status": "Active"},
			fields=["user_id", "name"],
			as_list=True,
		)
	)
	roles = _roles_of(names)
	return {"users": [_readiness(user, employees.get(user.name), roles.get(user.name, set())) for user in users]}


@frappe.whitelist(methods=["POST"])
def fix_roles(user):
	"""Give a team member the roles My Day needs. Never removes a role."""
	_assert_manager()
	if user not in _team_members():
		frappe.throw(_("{0} is not in sales or marketing.").format(user))
	doc = frappe.get_doc("User", user)
	missing = [role for role in MY_DAY_ROLES if role not in {row.role for row in doc.roles}]
	if missing:
		# The manager check above is the gate; Sales Managers cannot edit Users in Desk.
		doc.flags.ignore_permissions = True
		doc.add_roles(*missing)
	employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"})
	return _readiness(doc, employee, set(frappe.get_roles(user)))


@frappe.whitelist()
def my_readiness():
	"""What the signed-in person still needs before My Day works for them."""
	user = frappe.session.user
	employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"})
	return _readiness(frappe._dict(name=user), employee, set(frappe.get_roles(user)))


def _readiness(user, employee, roles):
	missing = ([] if employee else ["Employee record"]) + [
		f"{role} role" for role in MY_DAY_ROLES if role not in roles
	]
	return {
		"user": user.name,
		"full_name": user.get("full_name") or user.name,
		"user_image": user.get("user_image"),
		"employee": employee,
		"sales_user": "Sales User" in roles,
		"projects_user": "Projects User" in roles,
		"missing": missing,
		"ready": not missing,
	}


def _team_members():
	members = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "role": ["in", TEAM_ROLES]},
		pluck="parent",
		distinct=True,
	)
	return [member for member in members if member not in ("Administrator", "Guest")]


def _roles_of(users):
	roles = {}
	for row in frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "parent": ["in", users or [""]]},
		fields=["parent", "role"],
	):
		roles.setdefault(row.parent, set()).add(row.role)
	return roles


def _assert_manager():
	require_role(SALES_MANAGERS, _("Only Sales Managers and System Managers can manage the team."))


HOURS = "Host Availability"


@frappe.whitelist()
def get_host_hours(user):
	"""A host's weekly hours for booked meetings; empty means the site's booking hours."""
	_assert_manager()
	if not frappe.db.exists(HOURS, user):
		return {"user": user, "uses_default": True, "days": []}
	doc = frappe.get_doc(HOURS, user)
	days = [{"weekday": row.weekday, "starts": row.starts, "ends": row.ends} for row in doc.days]
	return {"user": user, "uses_default": not days, "days": days}


@frappe.whitelist(methods=["POST"])
def save_host_hours(user, days):
	_assert_manager()
	days = frappe.parse_json(days) if isinstance(days, str) else list(days or [])
	if not days:
		# No hours of their own: back to the site's booking hours.
		if frappe.db.exists(HOURS, user):
			frappe.delete_doc(HOURS, user, ignore_permissions=True)
		return get_host_hours(user)
	for row in days:
		if frappe.utils.get_time(row["ends"]) <= frappe.utils.get_time(row["starts"]):
			frappe.throw(_("{0}: the hours have to end after they start.").format(row["weekday"]))
	doc = frappe.get_doc(HOURS, user) if frappe.db.exists(HOURS, user) else frappe.new_doc(HOURS)
	doc.user = user
	doc.set("days", [{"weekday": row["weekday"], "starts": row["starts"], "ends": row["ends"]} for row in days])
	doc.save(ignore_permissions=True)
	return get_host_hours(user)
