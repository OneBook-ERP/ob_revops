"""Install and migrate for the task area. Only creates what is missing."""

from ob_revops.tasks.assignment import ensure_default_rules
from ob_revops.tasks.marketing import ensure_marketing_setup


def after_migrate():
	ensure_marketing_setup()
	ensure_default_rules()
