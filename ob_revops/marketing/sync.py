"""Running connectors: every run is a RevOps Sync Log row, success or failure, so a
silent gap in spend data shows up as a red row instead of a quiet dashboard.

Daily jobs re-read the last `sync_days` days (platforms restate recent numbers);
lead-form jobs run hourly so a LinkedIn lead isn't a day old before anyone sees it.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, getdate, now_datetime, today

from ob_revops.foundations.roles import MARKETING_MANAGERS, require_role
from ob_revops.marketing.connectors import apollo, google, linkedin, meta

# platform -> {job: (function, schedule)}
JOBS = {
	"Google Ads": {"spend": (google.sync_ads_spend, "daily")},
	"Meta Ads": {"spend": (meta.sync_insights, "daily")},
	"LinkedIn Ads": {"spend": (linkedin.sync_ad_analytics, "daily"), "leads": (linkedin.sync_lead_forms, "hourly")},
	"Apollo": {"enrich": (apollo.enrich_recent, "daily"), "replies": (apollo.import_replies, "hourly")},
	"GA4": {"organic": (google.sync_ga4, "daily")},
	"Search Console": {"organic": (google.sync_search_console, "daily")},
	"YouTube": {"organic": (google.sync_youtube, "daily")},
	"Instagram": {"organic": (meta.sync_instagram, "daily")},
	"LinkedIn Page": {"organic": (linkedin.sync_page, "daily")},
}


def run(platform, job, start=None, end=None):
	"""Run one job now. Returns the Sync Log name; never raises for a platform
	error — the log carries it."""
	function = JOBS[platform][job][0]
	integration = frappe.get_doc("RevOps Integration", platform)
	end = getdate(end or add_days(today(), -1))
	start = getdate(start or add_days(end, -(max(cint(integration.sync_days), 1) - 1)))
	log = frappe.get_doc(
		{"doctype": "RevOps Sync Log", "integration": platform, "job": job, "status": "Running", "started_at": now_datetime()}
	).insert(ignore_permissions=True)
	frappe.db.savepoint("revops_sync")
	try:
		rows = function(integration, start, end)
		log.update({"status": "Success", "rows": cint(rows)})
		integration.db_set("last_synced_at", now_datetime())
	except Exception as error:
		# Keep the log row; drop whatever the failed run half-wrote.
		frappe.db.rollback(save_point="revops_sync")
		log.update({"status": "Failed", "error": cstr(error)[:2000] or error.__class__.__name__})
		if not isinstance(error, frappe.ValidationError):
			frappe.log_error(title=f"RevOps sync {platform} {job}")
	log.finished_at = now_datetime()
	log.save(ignore_permissions=True)
	return log.name


def _scheduled(schedule):
	for platform in frappe.get_all("RevOps Integration", filters={"enabled": 1}, pluck="name"):
		for job, (_function, when) in JOBS.get(platform, {}).items():
			if when == schedule:
				frappe.enqueue(run, platform=platform, job=job, queue="long", job_id=f"revops-sync-{platform}-{job}", deduplicate=True)


def run_daily():
	_scheduled("daily")


def run_hourly():
	_scheduled("hourly")


# --- page API ----------------------------------------------------------------

CREDENTIAL_FIELDS = ("api_key", "client_id", "client_secret", "refresh_token", "access_token", "developer_token", "webhook_key")
SETTING_FIELDS = ("enabled", "account_id", "property_id", "login_customer_id", "api_version", "sync_days", "conversion_actions", "test_mode", "test_event_code")


def _assert_manager():
	require_role(MARKETING_MANAGERS, _("Only marketing managers can manage integrations."))


@frappe.whitelist()
def get_integrations():
	"""Every platform with its settings, which credentials are set (never their
	values), and its recent runs."""
	_assert_manager()
	result = []
	for platform in JOBS:
		doc = frappe.get_doc("RevOps Integration", platform) if frappe.db.exists("RevOps Integration", platform) else None
		result.append(
			{
				"platform": platform,
				"jobs": list(JOBS[platform]),
				"exists": bool(doc),
				**{field: (doc.get(field) if doc else None) for field in (*SETTING_FIELDS, "last_synced_at", "connected_by", "connected_on")},
				"credentials": {field: bool(doc and doc.get(field)) for field in CREDENTIAL_FIELDS},
				"logs": frappe.get_all(
					"RevOps Sync Log",
					filters={"integration": platform},
					fields=["name", "job", "status", "rows", "error", "started_at", "finished_at"],
					order_by="creation desc",
					limit=5,
				),
			}
		)
	return result


@frappe.whitelist(methods=["POST"])
def save_integration(platform, values):
	"""Settings are saved as given; a credential is only replaced when a new value
	is typed, so saving the form never blanks a stored secret."""
	_assert_manager()
	if platform not in JOBS:
		frappe.throw(_("Unknown platform {0}.").format(platform))
	values = frappe.parse_json(values) if isinstance(values, str) else values
	doc = frappe.get_doc("RevOps Integration", platform) if frappe.db.exists("RevOps Integration", platform) else frappe.new_doc("RevOps Integration")
	doc.platform = platform
	for field in SETTING_FIELDS:
		if field in values:
			doc.set(field, values[field])
	for field in CREDENTIAL_FIELDS:
		if cstr(values.get(field)).strip():
			doc.set(field, values[field].strip())
	doc.save(ignore_permissions=True)
	return platform


@frappe.whitelist(methods=["POST"])
def sync_now(platform, job, start=None, end=None):
	_assert_manager()
	if job not in JOBS.get(platform, {}):
		frappe.throw(_("{0} has no {1} job.").format(platform, job))
	if not frappe.db.get_value("RevOps Integration", platform, "enabled"):
		frappe.throw(_("Enable {0} first.").format(platform))
	frappe.enqueue(run, platform=platform, job=job, start=start, end=end, queue="long", now=frappe.flags.in_test)
	return {"queued": True}
