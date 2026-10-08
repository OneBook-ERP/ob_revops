"""The one place connectors talk to the outside world. Tests replace `request`
with recorded platform responses; nothing in the test suite calls a platform."""

import requests

TIMEOUT = 60


class PlatformError(Exception):
	"""A platform answered with an error. The message carries its own explanation,
	which is what ends up on the Sync Log."""


def request(method, url, *, params=None, json=None, data=None, headers=None):
	response = requests.request(method, url, params=params, json=json, data=data, headers=headers, timeout=TIMEOUT)
	if response.status_code >= 400:
		raise PlatformError(f"{response.status_code} from {url.split('?')[0]}: {response.text[:1000]}")
	if not response.content:
		return {}
	try:
		return response.json()
	except ValueError:
		return {"raw": response.text}
