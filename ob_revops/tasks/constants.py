"""The task area's vocabulary. CRM Task `task_type` and `outcome` are contracts
(docs/CONTRACTS.md): other areas read these exact values."""

TASK_TYPES = ["Call", "Email", "WhatsApp", "Meeting", "Demo", "Proposal", "Follow-up", "Other"]
OUTCOMES = ["Connected", "No Answer", "Call Back", "Not Interested", "Done"]
CALL_OUTCOMES = ["Connected", "No Answer", "Call Back", "Not Interested"]
MEETING_TYPES = ("Meeting", "Demo")
TASK_CLOSED = ("Done", "Canceled")

# Where an outcome takes a lead, and from which stages. Only forward moves that
# need no judgement: a lead never goes back, and nothing here disqualifies.
OUTCOME_STAGE_MOVES = {
	"Connected": ("Connected", ("New", "Attempting Contact")),
	"No Answer": ("Attempting Contact", ("New",)),
	"Call Back": ("Attempting Contact", ("New",)),
}

# ob_projects Task Types for marketing and sales-ops work.
MARKETING_TASK_TYPES = [
	"Content",
	"Social Post",
	"Paid Campaign",
	"SEO",
	"Outbound Sequence",
	"Event",
	"Partner",
	"Reporting",
]

# Internal projects, one per function, created by setup when missing.
INTERNAL_PROJECTS = ["Marketing – Content", "Marketing – Paid", "Marketing – Events", "Sales Ops – Outbound"]

# ob_projects bookkeeping a repeated task must start fresh on: Auto Repeat copies
# every field without no_copy, so a copy of a reviewed task would arrive bounced,
# rejected and already planned.
TASK_NO_COPY_FIELDS = [
	"cycle_status",
	"bounce_count",
	"last_rejection_reason",
	"last_rejection_by",
	"needs_clarification",
	"clarification_question",
	"clarification_requested_by",
	"planned_date",
	"planned_start",
	"planned_end",
	"ob_review_for",
	"completed_on",
]

DEFAULT_MEETING_NOTES = (
	"<h3>Meeting notes</h3>"
	"<p><strong>Who was there</strong></p><ul><li></li></ul>"
	"<p><strong>What they told us</strong></p><ul><li></li></ul>"
	"<p><strong>What we agreed</strong></p><ul><li></li></ul>"
	"<p><strong>Next step and date</strong></p><ul><li></li></ul>"
)

# Settings this area reads from FCRM Settings, with the value used when the site
# has never stored one (a single doctype ignores custom-field defaults once saved).
SETTING_DEFAULTS = {
	"send_morning_digest": 1,
	"digest_hour": 8,
	"send_overdue_alerts": 1,
	"speed_to_lead_minutes": 15,
	"stalled_after_days": 14,
	"meeting_minutes": 30,
	"meeting_notes_template": DEFAULT_MEETING_NOTES,
}
