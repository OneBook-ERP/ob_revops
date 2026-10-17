"""Connect Google and LinkedIn with a sign-in button, on Frappe's own OAuth client.

Frappe's Connected App does the authorization redirect, the callback and token
refresh, and keeps each person's token in a Token Cache. This module only knows
which platforms share a provider, the provider's endpoints and scopes, and who
connected: syncs run in the background, so they use the token of the person
recorded as `connected_by` on the platform's RevOps Integration.

Meta (a never-expiring System User token), Apollo (API key) and the Google Ads
developer token are pasted instead; no sign-in flow issues them.
"""

import frappe
from frappe import _
from frappe.utils import add_days, now_datetime

from ob_revops.foundations.roles import MARKETING_MANAGERS, require_role
from ob_revops.marketing.http import PlatformError

INTEGRATION = "RevOps Integration"
APP = "Connected App"
SUCCESS_URI = "/crm/ad-data?connected={provider}"
# LinkedIn refresh tokens last a year; the pane warns this long before.
LINKEDIN_RECONNECT_DAYS = 365

PROVIDERS = {
	"Google": {
		"platforms": ("Google Ads", "GA4", "Search Console", "YouTube"),
		"authorization_uri": "https://accounts.google.com/o/oauth2/v2/auth",
		"token_uri": "https://oauth2.googleapis.com/token",
		"revocation_uri": "https://oauth2.googleapis.com/revoke",
		"scopes": (
			"https://www.googleapis.com/auth/adwords",
			"https://www.googleapis.com/auth/analytics.readonly",
			"https://www.googleapis.com/auth/webmasters.readonly",
			"https://www.googleapis.com/auth/yt-analytics.readonly",
			"https://www.googleapis.com/auth/youtube.readonly",
		),
		# Without these Google returns no refresh token, and syncs stop within the hour.
		"query": {"access_type": "offline", "prompt": "consent"},
	},
	"LinkedIn Ads": {
		"platforms": ("LinkedIn Ads",),
		"authorization_uri": "https://www.linkedin.com/oauth/v2/authorization",
		"token_uri": "https://www.linkedin.com/oauth/v2/accessToken",
		"scopes": ("r_ads", "r_ads_reporting", "rw_conversions", "r_marketing_leadgen_automation"),
		"query": {},
	},
	"LinkedIn Page": {
		"platforms": ("LinkedIn Page",),
		"authorization_uri": "https://www.linkedin.com/oauth/v2/authorization",
		"token_uri": "https://www.linkedin.com/oauth/v2/accessToken",
		"scopes": ("r_organization_social", "r_organization_admin"),
		"query": {},
	},
}


def provider_of(platform):
	return next((name for name, spec in PROVIDERS.items() if platform in spec["platforms"]), None)


def app_name(provider):
	return frappe.db.get_value(APP, {"provider_name": f"RevOps {provider}"})


def record_name(provider):
	"""Fixed, so the redirect URI (it ends with the record name) is known before the
	record exists and can be registered with Google or LinkedIn in advance."""
	return f"revops-{frappe.scrub(provider).replace('_', '-')}"


def redirect_uri(provider):
	return f"{frappe.utils.get_url()}/api/method/frappe.integrations.doctype.connected_app.connected_app.callback/{record_name(provider)}"


def token(integration):
	"""The connecting person's current access token, refreshed by Frappe when stale."""
	provider = provider_of(integration.platform)
	app = app_name(provider)
	user = integration.get("connected_by")
	cache = frappe.get_doc(APP, app).get_active_token(user) if app and user else None
	value = cache.get_password("access_token", raise_exception=False) if cache else None
	if not value:
		raise PlatformError(
			_("{0}: connect {1} again in CRM Settings > RevOps > Ad & Organic Data.").format(integration.platform, provider)
		)
	return value


@frappe.whitelist()
def get_providers():
	require_role(MARKETING_MANAGERS, _("Only marketing managers can manage integrations."))
	return [status(name) for name in PROVIDERS]


def status(provider):
	app = app_name(provider)
	connected = frappe.db.get_value(
		INTEGRATION,
		{"platform": ["in", PROVIDERS[provider]["platforms"]], "connected_by": ["is", "set"]},
		["connected_by", "connected_on"],
		as_dict=True,
	)
	reconnect_by = None
	if connected and provider.startswith("LinkedIn"):
		reconnect_by = add_days(connected.connected_on, LINKEDIN_RECONNECT_DAYS)
	return {
		"provider": provider,
		"platforms": list(PROVIDERS[provider]["platforms"]),
		"has_client": bool(app and frappe.db.get_value(APP, app, "client_id")),
		"redirect_uri": frappe.db.get_value(APP, app, "redirect_uri") if app else redirect_uri(provider),
		"connected_by": connected.connected_by if connected else None,
		"connected_on": connected.connected_on if connected else None,
		"reconnect_by": reconnect_by,
	}


@frappe.whitelist(methods=["POST"])
def save_client(provider, client_id, client_secret=None):
	"""The OAuth client from Google Cloud or the LinkedIn developer app, entered once."""
	require_role(MARKETING_MANAGERS, _("Only marketing managers can manage integrations."))
	spec = _spec(provider)
	name = app_name(provider)
	app = frappe.get_doc(APP, name) if name else frappe.new_doc(APP)
	app.update(
		{
			"provider_name": f"RevOps {provider}",
			"client_id": (client_id or "").strip(),
			"authorization_uri": spec["authorization_uri"],
			"token_uri": spec["token_uri"],
			"revocation_uri": spec.get("revocation_uri"),
		}
	)
	if (client_secret or "").strip():
		app.client_secret = client_secret.strip()
	app.set("scopes", [{"scope": scope} for scope in spec["scopes"]])
	app.set("query_parameters", [{"key": key, "value": value} for key, value in spec["query"].items()])
	if app.is_new():
		# Named up front: Connected App works out its redirect URI from the name in validate.
		app.name = record_name(provider)
		app.flags.name_set = True
	app.save(ignore_permissions=True)
	return status(provider)


@frappe.whitelist(methods=["POST"])
def start(provider):
	"""The provider's consent page; Frappe's callback brings the person back to the pane."""
	require_role(MARKETING_MANAGERS, _("Only marketing managers can manage integrations."))
	name = app_name(_provider_name(provider))
	if not name or not frappe.db.get_value(APP, name, "client_id"):
		frappe.throw(_("Enter the {0} OAuth client first.").format(provider))
	app = frappe.get_doc(APP, name)
	return app.initiate_web_application_flow(user=frappe.session.user, success_uri=SUCCESS_URI.format(provider=provider))


@frappe.whitelist(methods=["POST"])
def confirm(provider):
	"""After the callback: record the signed-in person as the one whose token syncs use."""
	require_role(MARKETING_MANAGERS, _("Only marketing managers can manage integrations."))
	from frappe.integrations.doctype.connected_app.connected_app import has_token

	name = app_name(_provider_name(provider))
	if not (name and has_token(name, frappe.session.user)):
		frappe.throw(_("{0} did not finish connecting. Try Connect again.").format(provider))
	for platform in PROVIDERS[provider]["platforms"]:
		doc = _integration(platform)
		doc.update({"connected_by": frappe.session.user, "connected_on": now_datetime()})
		doc.save(ignore_permissions=True)
	return status(provider)


@frappe.whitelist(methods=["POST"])
def disconnect(provider):
	require_role(MARKETING_MANAGERS, _("Only marketing managers can manage integrations."))
	name = app_name(_provider_name(provider))
	for platform in PROVIDERS[provider]["platforms"]:
		user = frappe.db.get_value(INTEGRATION, platform, "connected_by")
		if name and user and frappe.db.exists("Token Cache", f"{name}-{user}"):
			frappe.delete_doc("Token Cache", f"{name}-{user}", ignore_permissions=True)
		if frappe.db.exists(INTEGRATION, platform):
			frappe.db.set_value(INTEGRATION, platform, {"connected_by": None, "connected_on": None})
	return status(provider)


def _integration(platform):
	if frappe.db.exists(INTEGRATION, platform):
		return frappe.get_doc(INTEGRATION, platform)
	return frappe.get_doc({"doctype": INTEGRATION, "platform": platform})


def _spec(provider):
	return PROVIDERS[_provider_name(provider)]


def _provider_name(provider):
	if provider not in PROVIDERS:
		frappe.throw(_("Unknown provider {0}.").format(provider))
	return provider
