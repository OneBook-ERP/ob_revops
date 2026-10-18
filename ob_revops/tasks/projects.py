"""Which ob_projects projects CRM offers: the open ones of teams ticked "Share
outside OB Projects" (OB Team `share_outside`, owned by ob_projects). New projects
made from CRM are internal and belong to one of those teams."""

import frappe
from frappe import _

from ob_projects.api.access import assert_internal

SHARE_FIELD = "share_outside"


def shared_teams():
	if not frappe.get_meta("OB Team").has_field(SHARE_FIELD):
		return []
	return frappe.get_all("OB Team", filters={SHARE_FIELD: 1}, pluck="name", order_by="team_name asc")


def crm_projects():
	teams = shared_teams()
	if not teams:
		return []
	return frappe.get_all(
		"Project",
		filters={"ob_team": ["in", teams], "status": "Open"},
		fields=["name", "project_name", "ob_team"],
		order_by="project_name asc",
	)


def is_crm_project(project):
	return any(row.name == project for row in crm_projects())


@frappe.whitelist(methods=["POST"])
def create_crm_project(project_name, ob_team):
	"""An internal project for a shared team, made from CRM's New task dialog."""
	assert_internal()
	if ob_team not in shared_teams():
		frappe.throw(_("Pick a team that shares its projects with CRM."))
	from ob_projects.api.projects import create_project

	project = create_project(project_name=project_name, customer=None, ob_team=ob_team, engagement="Internal")
	return {"value": project["name"], "label": project["project_name"], "team": ob_team}
