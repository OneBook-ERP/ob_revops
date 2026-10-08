"""Hooks contributed by each area of the app, one module per area.

hooks.py asks `merged(name)` for doc_events and scheduler_events, so areas add
hooks in their own module here instead of all editing hooks.py. A module defines
any of the names below as plain dicts; same-key handlers are combined into lists,
which Frappe runs in order.
"""

import importlib
import pkgutil


def merged(name):
	result = {}
	for module_info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
		part = getattr(importlib.import_module(f"{__name__}.{module_info.name}"), name, None)
		if part:
			_merge(result, part)
	return result


def _merge(into, part):
	for key, value in part.items():
		if isinstance(value, dict):
			_merge(into.setdefault(key, {}), value)
			continue
		handlers = value if isinstance(value, list) else [value]
		existing = into.get(key)
		into[key] = ([existing] if isinstance(existing, str) else existing or []) + handlers
