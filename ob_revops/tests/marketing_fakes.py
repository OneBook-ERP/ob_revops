"""A stand-in for ob_revops.marketing.http.request that answers with recorded platform
responses, and helpers to set up integrations for connector tests."""

import json
import os
from unittest.mock import patch

import frappe

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "marketing")


def fixture(name):
	with open(os.path.join(FIXTURES, name)) as handle:
		return json.load(handle)


class FakePlatform:
	"""routes: [(method, url fragment, fixture name or callable)]; first match wins.
	Every call is kept in .calls so tests can check what was sent."""

	def __init__(self, routes):
		self.routes = routes
		self.calls = []

	def __call__(self, method, url, *, params=None, json=None, data=None, headers=None):
		self.calls.append({"method": method, "url": url, "params": params, "json": json, "data": data, "headers": headers or {}})
		for route_method, fragment, answer in self.routes:
			if route_method == method and fragment in url:
				return answer(url, params, json) if callable(answer) else fixture(answer)
		raise AssertionError(f"Unexpected call {method} {url}")

	def patch(self):
		return patch("ob_revops.marketing.http.request", self)

	def called(self, fragment):
		return [call for call in self.calls if fragment in call["url"]]


def integration(platform, connected_token=None, **values):
	"""connected_token: the platform signs in through Connect (Google, LinkedIn) with this token."""
	if frappe.db.exists("RevOps Integration", platform):
		frappe.delete_doc("RevOps Integration", platform, force=True)
	doc = frappe.get_doc({"doctype": "RevOps Integration", "platform": platform, "enabled": 1, **values}).insert(ignore_permissions=True)
	if connected_token:
		connect(platform, connected_token)
	return doc


def connect(platform, access_token="ya29.test-token"):
	"""What a finished Connect leaves behind: the provider's Connected App, the signed-in
	person's live Token Cache, and that person recorded on the integration."""
	from frappe.utils import now_datetime

	from ob_revops.marketing import oauth

	provider = oauth.provider_of(platform)
	oauth.save_client(provider, "test-client", "test-secret")
	app = oauth.app_name(provider)
	user = frappe.session.user
	name = f"{app}-{user}"
	if frappe.db.exists("Token Cache", name):
		frappe.delete_doc("Token Cache", name, ignore_permissions=True)
	cache = frappe.get_doc({"doctype": "Token Cache", "user": user, "connected_app": app})
	cache.insert(ignore_permissions=True)
	cache.update_data({"access_token": access_token, "refresh_token": "test-refresh", "expires_in": 3600, "token_type": "Bearer"})
	frappe.db.set_value("RevOps Integration", platform, {"connected_by": user, "connected_on": now_datetime()})


def ensure_rate(currency, rate, date="2026-09-30"):
	for name in (currency, "INR"):
		if not frappe.db.exists("Currency", name):
			frappe.get_doc({"doctype": "Currency", "currency_name": name, "enabled": 1}).insert(ignore_permissions=True)
	if not frappe.db.exists("Currency Exchange", {"from_currency": currency, "to_currency": "INR", "date": date}):
		frappe.get_doc(
			{"doctype": "Currency Exchange", "date": date, "from_currency": currency, "to_currency": "INR", "exchange_rate": rate, "for_buying": 1, "for_selling": 1}
		).insert(ignore_permissions=True)
