# Roles, permissions and money visibility re-apply on every migrate, so marketing
# doctypes built after this app was installed pick them up.
after_install = "ob_revops.foundations.setup.run"
after_migrate = "ob_revops.foundations.setup.run"
