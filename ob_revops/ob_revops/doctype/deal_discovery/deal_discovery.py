from frappe.model.document import Document

MODULE_FIELDS = (
	"mod_accounting",
	"mod_selling",
	"mod_buying",
	"mod_stock",
	"mod_manufacturing",
	"mod_quality",
	"mod_hr_payroll",
	"mod_projects",
	"mod_gst",
	"mod_crm",
)

# The questions discovery must answer before the deal leaves Discovery Done.
QUESTIONS = (
	("current_system", "Current system"),
	("users_count", "Number of users"),
	("modules", "Modules needed"),
	("pain_points", "Pain points"),
	("go_live_by", "Timeline"),
	("budget_band", "Budget"),
)


class DealDiscovery(Document):
	def unanswered(self):
		return [label for fieldname, label in QUESTIONS if not self._answered(fieldname)]

	def _answered(self, fieldname):
		if fieldname == "modules":
			return any(self.get(f) for f in MODULE_FIELDS) or bool(self.other_modules)
		return bool(self.get(fieldname))
