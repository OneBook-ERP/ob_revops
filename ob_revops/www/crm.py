# ob_revops/www/crm.html (built by crm_ui/build.mjs) replaces CRM's page, and a
# www page takes its context from the .py beside it, so reuse CRM's own.
from crm.www.crm import get_context, no_cache  # noqa: F401
