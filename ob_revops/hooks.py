app_name = "ob_revops"
app_title = "OB RevOps"
app_publisher = "Harris2609"
app_description = "Marketing and sales operations for OneBook on Frappe CRM: lead model, attribution, ad spend and funnel metrics"
app_email = "harris@xoro.in"
app_license = "mit"

# Apps
# ------------------

required_apps = ["crm", "ob_projects"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "ob_revops",
# 		"logo": "/assets/ob_revops/logo.png",
# 		"title": "OB RevOps",
# 		"route": "/ob_revops",
# 		"has_permission": "ob_revops.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `ob_revops/dock/ob_revops/ob_revops.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/ob_revops/css/ob_revops.css"
# app_include_js = "/assets/ob_revops/js/ob_revops.js"

# include js, css files in header of web template
# web_include_css = "/assets/ob_revops/css/ob_revops.css"
# web_include_js = "/assets/ob_revops/js/ob_revops.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "ob_revops/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "ob_revops/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "ob_revops.utils.jinja_methods",
# 	"filters": "ob_revops.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "ob_revops.install.before_install"
after_install = "ob_revops.setup.after_install"
after_migrate = "ob_revops.setup.after_migrate"

# Uninstallation
# ------------

# before_uninstall = "ob_revops.uninstall.before_uninstall"
# after_uninstall = "ob_revops.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "ob_revops.utils.before_app_install"
# after_app_install = "ob_revops.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "ob_revops.utils.before_app_uninstall"
# after_app_uninstall = "ob_revops.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "ob_revops.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "ob_revops.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["ob_revops.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"ob_revops.tasks.all"
# 	],
# 	"daily": [
# 		"ob_revops.tasks.daily"
# 	],
# 	"hourly": [
# 		"ob_revops.tasks.hourly"
# 	],
# 	"weekly": [
# 		"ob_revops.tasks.weekly"
# 	],
# 	"monthly": [
# 		"ob_revops.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "ob_revops.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "ob_revops.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "ob_revops.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "ob_revops.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["ob_revops.utils.before_request"]
# after_request = ["ob_revops.utils.after_request"]

# Job Events
# ----------
# before_job = ["ob_revops.utils.before_job"]
# after_job = ["ob_revops.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"ob_revops.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []


# Public booking pages (sales.booking_page); /book/manage before the slug rule.
website_route_rules = [
	{"from_route": "/book/manage", "to_route": "book-manage"},
	{"from_route": "/book/<slug>", "to_route": "book"},
]

# Each area of the app declares its hooks in ob_revops/hook_parts/<area>.py.
from ob_revops.hook_parts import listed as _listed_hooks  # noqa: E402
from ob_revops.hook_parts import merged as _merged_hooks  # noqa: E402

# Core setup first, then each area's own (lists of dotted paths).
after_install = [after_install, *_listed_hooks("after_install")]
after_migrate = [after_migrate, *_listed_hooks("after_migrate")]

doc_events = _merged_hooks("doc_events")
scheduler_events = _merged_hooks("scheduler_events")
override_whitelisted_methods = _merged_hooks("override_whitelisted_methods")
permission_query_conditions = _merged_hooks("permission_query_conditions")
has_permission = _merged_hooks("has_permission")
ob_projects_day_sources = _listed_hooks("ob_projects_day_sources")
