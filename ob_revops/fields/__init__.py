"""Custom fields contributed by each area of the app, one module per area.

A module here defines `get_custom_fields() -> {doctype: [field dicts]}`;
`ob_revops.custom_fields.get_custom_fields` merges them with the core set, so
areas add fields without editing a shared file.
"""

import importlib
import pkgutil


def collect():
	merged = {}
	for module_info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
		module = importlib.import_module(f"{__name__}.{module_info.name}")
		for doctype, fields in module.get_custom_fields().items():
			merged.setdefault(doctype, []).extend(fields)
	return merged
