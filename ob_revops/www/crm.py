# ob_revops/www/crm.html (built by crm_ui/build.mjs) replaces CRM's page, and a
# www page takes its context from the .py beside it, so reuse CRM's own.
import frappe
from crm.www.crm import get_context as crm_context
from crm.www.crm import no_cache


def get_context():
	context = crm_context()
	# window.revops_roles: which RevOps settings panes the Settings modal shows.
	context.boot.revops_roles = frappe.get_roles()
	return context
