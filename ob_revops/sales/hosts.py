"""Who takes a booked slot.

The person who already owns the lead or deal presents when they host this meeting
type and are free then; otherwise the type's host mode decides:

- One person: that host.
- Group: the first host, in the type's list order, who is free.
- Round robin: of the hosts free then, whoever has had the fewest bookings of this
  type in the last 30 days (by meeting time; cancelled ones don't count); a tie goes
  to whoever met a visitor least recently.
"""

import frappe
from frappe.utils import add_days, get_datetime, now_datetime

from ob_revops.sales.availability import free_slots

FAIRNESS_DAYS = 30


def choose_host(meeting_type, start, existing_owner=None):
	meeting_type = meeting_type if not isinstance(meeting_type, str) else frappe.get_doc("Meeting Type", meeting_type)
	start = get_datetime(start)
	hosts = [row.user for row in meeting_type.hosts]
	free = [user for user in hosts if start in free_slots(meeting_type, user, start.date())]
	if not free:
		return None
	if existing_owner in free:
		return existing_owner
	if meeting_type.host_mode == "Round robin":
		return min(free, key=lambda user: _turn(meeting_type.name, user))
	return free[0]


def _turn(meeting_type, user):
	"""Sort key: fewer meetings in the last 30 days first, then the one whose last
	meeting was longest ago. Counted by meeting time, the turn being taken."""
	starts = frappe.get_all(
		"Booking",
		filters={
			"meeting_type": meeting_type,
			"host": user,
			"status": ["!=", "Cancelled"],
			"starts_on": [">=", add_days(now_datetime(), -FAIRNESS_DAYS)],
		},
		pluck="starts_on",
	)
	return (len(starts), max(map(get_datetime, starts)) if starts else get_datetime("1900-01-01"))
