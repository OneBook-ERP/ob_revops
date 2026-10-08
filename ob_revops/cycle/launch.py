"""Launch: a campaign going Live gets its launch checklist as ob_projects Tasks.

One Task per checklist line, in the marketing internal project, each pointing back
at the campaign through ob_projects' own `context_doctype`/`context_record`, so
the work shows on the team's boards and in My Day like any other task. Tasks are
made through ob_projects' endpoints, never by writing its doctypes behind its back.

The work runs after the campaign's save commits: ob_projects' endpoints roll back
and retry on a write conflict, which inside the campaign's own save would throw
the campaign away with it. Automation acts as Administrator because the person
flipping the campaign to Live need not be an ob_projects team member.
"""

from contextlib import contextmanager

import frappe
from frappe.utils import today

from ob_revops.cycle import settings

MARKETING_PROJECT_NAME = "Marketing – Paid"
CONTEXT_DOCTYPE = "UTM Campaign"

DEFAULT_LAUNCH_CHECKLIST = [
	"Landing page live and on brand",
	"Lead form posts to CRM with source, campaign and offer",
	"UTM links built for every ad and post",
	"Conversion tracking firing (Google tag, Meta pixel, LinkedIn Insight)",
	"Test lead submitted and seen in CRM",
	"Ads approved and budget caps set",
	"Owner briefed on the hand-off SLA",
]


def on_campaign_update(doc, method=None):
	if doc.get("campaign_status") != "Live" or not doc.has_value_changed("campaign_status"):
		return
	if launch_tasks(doc.name):
		return
	frappe.enqueue(
		"ob_revops.cycle.launch.create_launch_checklist",
		campaign=doc.name,
		enqueue_after_commit=True,
		now=frappe.flags.in_test,
	)


def create_launch_checklist(campaign):
	"""Make the launch tasks for a campaign once; returns their names."""
	existing = launch_tasks(campaign)
	if existing:
		return [task.name for task in existing]
	from ob_projects.api.tasks import quick_add_task, update_task

	values = frappe.db.get_value(CONTEXT_DOCTYPE, campaign, ["start_date"], as_dict=True)
	owner = _campaign_owner(campaign)
	names = []
	with _as_administrator():
		project = marketing_project()
		for item in checklist_items():
			card = quick_add_task(
				subject=f"{campaign}: {item}",
				project=project,
				assignee=owner,
				exp_end_date=values.start_date or today(),
			)
			update_task(card["name"], {"context_doctype": CONTEXT_DOCTYPE, "context_record": campaign})
			names.append(card["name"])
	return names


def launch_tasks(campaign):
	return frappe.get_all(
		"Task",
		filters={"context_doctype": CONTEXT_DOCTYPE, "context_record": campaign},
		fields=["name", "subject", "status", "exp_end_date"],
		order_by="creation asc",
	)


def checklist_items():
	text = settings.get("launch_checklist") or ""
	items = [line.strip() for line in text.splitlines() if line.strip()]
	return items or DEFAULT_LAUNCH_CHECKLIST


def marketing_project():
	"""The settings' project, else the internal "Marketing – Paid", made on first use."""
	chosen = settings.get("marketing_project")
	if chosen and frappe.db.exists("Project", chosen):
		return chosen
	found = frappe.db.get_value("Project", {"project_name": MARKETING_PROJECT_NAME}, "name")
	if found:
		return found
	from ob_projects.api.projects import create_project

	return create_project(project_name=MARKETING_PROJECT_NAME, customer=None, engagement="Internal")["name"]


def _campaign_owner(campaign):
	if not frappe.get_meta(CONTEXT_DOCTYPE).has_field("campaign_owner"):
		return None
	owner = frappe.db.get_value(CONTEXT_DOCTYPE, campaign, "campaign_owner")
	return owner if owner and frappe.db.get_value("User", owner, "enabled") else None


@contextmanager
def _as_administrator():
	user = frappe.session.user
	frappe.set_user("Administrator")
	try:
		yield
	finally:
		frappe.set_user(user)
