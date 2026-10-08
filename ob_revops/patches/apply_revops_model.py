from ob_revops.setup import apply_model, ensure_custom_fields, seed_settings


def execute():
	# Patches run before after_migrate, so the fields the mapping fills must be
	# created here first.
	ensure_custom_fields()
	apply_model()
	seed_settings()
