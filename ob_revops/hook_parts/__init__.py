"""Hooks contributed by each area of the app, one module per area.

hooks.py asks `merged(name)` for doc_events and scheduler_events, so areas add
hooks in their own module here instead of all editing hooks.py. A module defines
doc_events and scheduler_events as plain dicts; same-key handlers are combined
into lists, which Frappe runs in order. after_install and after_migrate are a
dotted path or a list of them, read by `listed` and run after core setup.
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


def listed(name):
	"""List-shaped hooks (after_install, after_migrate, ob_projects_day_sources) from every area, in module order."""
	result = []
	for module_info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
		part = getattr(importlib.import_module(f"{__name__}.{module_info.name}"), name, None)
		if part:
			result.extend([part] if isinstance(part, str) else part)
	return result


def _merge(into, part):
	for key, value in part.items():
		if isinstance(value, dict):
			_merge(into.setdefault(key, {}), value)
			continue
		handlers = value if isinstance(value, list) else [value]
		existing = into.get(key)
		into[key] = ([existing] if isinstance(existing, str) else existing or []) + handlers
