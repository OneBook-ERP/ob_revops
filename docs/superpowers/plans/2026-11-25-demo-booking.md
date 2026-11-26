# Demo Booking (Calendly replacement) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Calendly iframe and link with ob_revops' own branded booking: meeting types in CRM Settings, live availability from My Day, round robin hosts, bookings that become leads, tasks, My Day blocks and Meet events, emails and reminders, and a Demos page.

**Architecture:** Two new doctypes, Meeting Type and Booking, own the scheduling state; a Booking produces what CRM already understands (CRM Lead via `create_inbound_lead`, a Demo CRM Task, OB Time Entry blocks, a Frappe Event synced to Google). Availability is computed live from working hours, holidays, leave, My Day blocks and synced Google events. A server-rendered www page (design C, compact inside an iframe) and two CRM pages (Meeting Types settings pane, Demos sidebar page) sit on top.

**Tech Stack:** Frappe v16 (Python 3.14), Frappe CRM 1.92 frontend (Vue 3, frappe-ui 1.0.0-rc.2) via `crm_ui/build.mjs`, ob_projects (OB Time Entry, `blocks_for`), ERPNext (Employee, Holiday List), HRMS when installed (Leave Application).

**Spec:** `docs/superpowers/specs/2026-11-25-demo-booking-design.md`

## Global Constraints

- Never edit `apps/crm`; CRM UI changes only through `crm_ui/pages/*.json`, `crm_ui/src/revops/` and anchored edits in `crm_ui/build.mjs`.
- ob_projects learns nothing about bookings; all hooks on OB Time Entry live in ob_revops.
- Leads enter only through `ob_revops.marketing.capture.create_inbound_lead(person, last_touch, first_touch, offer, source, campaign, consent, message, extra)`.
- New doctypes: module `OB RevOps`, folder `ob_revops/ob_revops/doctype/`; permissions via `foundations/permissions.py` (`DOCTYPE_ACCESS`).
- Times are stored in the site time zone (`Asia/Kolkata` on atom); guest APIs exchange UTC ISO-8601 strings; the page shows the visitor's time zone.
- Public address `onebook.app/book/<slug>`; the page also answers on the site itself at `/book/<slug>`. FCRM Settings field `booking_public_base_url` (default: the site URL) builds every link in emails and "copy link".
- Seeded meeting type, only when none exists: title "Free Process Audit", slug `free-process-audit`, 30 min, Round robin, no hosts, values from today's `booking_*` settings.
- Round robin fairness: fewest non-cancelled bookings of that type in the last 30 days; tie → least recently booked. Group: first free host in list order. Existing lead/deal owner presents when they are a host of the type and free.
- Also-invite and added people never narrow slots.
- Tests: `tools/locked bench --site project-test.localhost run-tests --app ob_revops --module ob_revops.tests.<module>`; behaviour-named tests; never run tests on `project.localhost`.
- No data changes on atom; this plan ends with code on a branch.

## Review Focus

1. **Two visitors confirm the same slot at once** → exactly one booking; the other gets "That time was just taken. Pick another one." (Task 4: `test_two_bookings_for_one_slot_leave_one`.)
2. **Visitor in another time zone (Denmark)** → slots shown and emailed in their zone, stored in site time, no off-by-hours. (Task 2: `test_slots_are_returned_in_utc`; Task 7: `test_visitor_email_uses_visitor_time_zone`.)
3. **Host drags a booking block on My Day or the event is moved in Google** → My Day refuses the drag; a Google move reschedules the booking and the visitor is emailed. (Task 4: `test_a_booking_block_cannot_be_moved_on_my_day`; Task 5: `test_moving_the_event_in_google_reschedules_the_booking`.)
4. **Meeting type with no active hosts, or every host on leave** → page says it isn't taking bookings / shows no days; `book` refuses; nothing half-created. (Task 2: `test_no_hosts_means_no_slots`; Task 8: `test_page_for_a_type_without_hosts_says_closed`.)
5. **Booker is already a lead with duplicate records** → books against the matched lead, no new lead, owner presents if eligible. (Task 4: `test_existing_lead_is_reused_and_owner_presents`.)

---

## File Structure

| File | Responsibility |
|---|---|
| `ob_revops/ob_revops/doctype/meeting_type/` (+ `meeting_type_host/`, `meeting_type_invite/`) | Meeting Type and its host / also-invite rows |
| `ob_revops/ob_revops/doctype/booking/` (+ `booking_attendee/`) | Booking and its attendee rows |
| `ob_revops/ob_revops/doctype/host_availability/` (+ `host_availability_day/`) | One per user: weekly working hours |
| `ob_revops/fields/sales.py` | `booking_public_base_url` on FCRM Settings |
| `ob_revops/sales/availability.py` | Working hours, busy intervals, free slots per host and per type |
| `ob_revops/sales/hosts.py` | Choosing the host for a slot |
| `ob_revops/sales/bookings.py` | Book, reschedule, cancel, outcomes, add person; the side effects |
| `ob_revops/sales/booking_mail.py` | `.ics`, visitor and host emails, reminder job |
| `ob_revops/sales/booking_page.py` | Guest endpoints for the page and manage page |
| `ob_revops/www/book.html`, `book.py` | Public page (design C / compact in iframe) |
| `ob_revops/www/book_manage.html`, `book_manage.py` | Visitor's reschedule / cancel page |
| `ob_revops/sales/booking.py` | Existing per-lead link: now builds `/book/<default slug>?k=`; old `/book-demo` redirects |
| `ob_revops/sales/demos.py` | CRM API for the Demos page and Meeting Types pane |
| `crm_ui/pages/demos.json`, `crm_ui/src/revops/sales/Demos.vue` | Demos sidebar page |
| `crm_ui/pages/meeting_types.json`, `crm_ui/src/revops/sales/MeetingTypes.vue` | Settings → RevOps → Meeting Types |
| `crm_ui/src/revops/foundations/TeamSetup.vue`, `ob_revops/foundations/team.py` | Host working hours |
| `ob_revops/api/my_day.py`, `ob_revops/tasks/calendar.py`, `ob_revops/hook_parts/sales.py`, `ob_revops/foundations/permissions.py`, `ob_revops/sales/setup.py` | Integration points |
| `ob_revops/tests/booking_fixtures.py`, `ob_revops/tests/test_sales_booking_*.py` | Tests |

---

### Task 1: Doctypes, permissions, settings, seed

**Files:**
- Create: the six doctype folders above (JSON + controller `.py` + `__init__.py`), `ob_revops/tests/booking_fixtures.py`, `ob_revops/tests/test_sales_booking_model.py`
- Modify: `ob_revops/fields/sales.py`, `ob_revops/foundations/permissions.py`, `ob_revops/sales/setup.py`

**Interfaces:**
- Produces:
  - **Meeting Type** (autoname `field:slug`): `title` Data*, `slug` Data* unique (lowercase, `[a-z0-9-]`), `active` Check=1, `minutes` Int=30, `buffer_minutes` Int=15, `host_mode` Select `One person|Group|Round robin`*, `hosts` Table(Meeting Type Host: `user` Link User*, `idx` order), `also_invite` Table(Meeting Type Invite: `user` Link User*), `min_notice_hours` Int, `days_ahead` Int, `max_per_host_per_day` Int=4, `location` Select `Google Meet|Phone|Office|Fixed link`, `location_detail` Data, `ask_staff_size` Check, `ask_current_system` Check, `ask_notes` Check=1, `headline`, `pitch` Small Text, `bullets` Small Text (one per line), `testimonial` Data, `offer` Link Lead Offer, `remind_visitor_24h` Check=1, `remind_visitor_1h` Check=1, `remind_host_15m` Check=1, `embed_domains` Small Text (one per line).
  - **Booking** (autoname `hash`): `meeting_type` Link*, `status` Select `Booked|Rescheduled|Cancelled|Held|No-show`=Booked, `starts_on`/`ends_on` Datetime*, `host` Link User*, `attendees` Table(Booking Attendee: `user` Link User*, `role` Select `Host|Invited|Added`), `visitor_name`, `visitor_email`*, `visitor_mobile`, `visitor_company`, `visitor_time_zone` Data, `answers` JSON, `reference_doctype` Select `CRM Lead|CRM Deal`, `reference_name` Dynamic Link, `crm_task` Link CRM Task, `meet_link` Data, `manage_token` Data (hidden, unique), `touch` JSON, `consent` Check, `sent_24h`/`sent_1h`/`sent_15m` Check (hidden).
  - **Host Availability** (autoname `field:user`): `user` Link User*, `days` Table(Host Availability Day: `weekday` Select `Mon..Sun`*, `starts` Time, `ends` Time; a missing weekday = off).
  - FCRM Settings `booking_public_base_url` Data (in the existing "Demo Booking Page" section).
  - `ob_revops.sales.setup.ensure_meeting_type() -> str | None` (name of the seeded type, or None when one exists).
  - `booking_fixtures.make_host(suffix) -> str` (User + Employee + Sales User + Projects User, like `test_my_day.make_salesperson`), `make_type(**values) -> Document`.

- [ ] **Step 1: Write the failing tests** in `test_sales_booking_model.py`:
  - `test_a_slug_is_lowercase_and_url_safe`: inserting `slug="Free Audit!"` raises `frappe.ValidationError`.
  - `test_one_person_mode_needs_exactly_one_host`: two hosts with `host_mode="One person"` raises.
  - `test_round_robin_without_hosts_saves_but_is_closed`: saves; `doc.is_open()` is False.
  - `test_seed_creates_the_free_process_audit_once`: `ensure_meeting_type()` returns `"free-process-audit"` with `minutes == 30`, `host_mode == "Round robin"`; a second call returns None.
  - `test_a_sales_user_cannot_edit_meeting_types`: as a Sales User, `frappe.has_permission("Meeting Type", "write")` is False; Sales Manager True.
- [ ] **Step 2: Run** `... --module ob_revops.tests.test_sales_booking_model` → fails (doctype missing).
- [ ] **Step 3: Create the doctypes** (JSON fields as above), `MeetingType.validate()` (slug rule, one-person rule), `MeetingType.is_open() -> bool` (active and ≥1 host), `Booking.before_insert()` sets `manage_token = frappe.generate_hash(length=32)`.
- [ ] **Step 4: Permissions:** `DOCTYPE_ACCESS["Meeting Type"] = {"Sales Manager": FULL, "System Manager": FULL, "Sales User": READ, "Marketing User": READ}`, `["Booking"] = {"Sales Manager": FULL, "Sales User": EDIT}`, `["Host Availability"] = {"Sales Manager": FULL, "System Manager": FULL, "Sales User": READ}`. Add `booking_public_base_url` field. Call `ensure_meeting_type` as a new step in `sales.setup.after_migrate` (inside the per-step loop).
- [ ] **Step 5: Migrate** `tools/locked bench --site project-test.localhost migrate` and `... project.localhost migrate`; run the module → PASS.
- [ ] **Step 6: Commit** `feat(booking): meeting type, booking and host availability doctypes`.

### Task 2: Availability

**Files:** Create `ob_revops/sales/availability.py`, `ob_revops/tests/test_sales_booking_availability.py`

**Interfaces:**
- Consumes: Task 1 doctypes; `ob_projects.api.blocks.blocks_for(users, from_date, to_date)`.
- Produces:
  - `working_hours(user, day) -> tuple[datetime, datetime] | None` — Host Availability row for the weekday, else site default (`booking_day_start/end/working_days` via `sales.settings.setting`), None when off, on a holiday of the Employee's `holiday_list`, on approved HRMS leave (only if `"hrms"` installed), or on a submitted-timesheet day.
  - `busy(user, day) -> list[tuple[datetime, datetime]]` — My Day blocks (each block for a Booking extended by its type's `buffer_minutes`) plus the user's Frappe Events with `sync_with_google_calendar=1` (owner or participant), status not Cancelled.
  - `free_slots(meeting_type, user, day) -> list[datetime]` — starts stepping by `minutes` from working-hours start; slot + `minutes` ≤ end; no overlap with `busy`; ≥ now + `min_notice_hours`; day ≤ today + `days_ahead`; fewer than `max_per_host_per_day` non-cancelled bookings of the type that day.
  - `slots_for_type(meeting_type, day) -> dict[datetime, list[str]]` — start → hosts free then, over active hosts; `{}` when `not is_open()`.
  - `days_with_slots(meeting_type) -> list[date]`.
  - `to_utc_iso(dt) -> str`, `from_utc_iso(value) -> datetime` (site tz via `frappe.utils.get_system_timezone`).

- [ ] **Step 1: Failing tests:**
  - `test_slots_follow_the_hosts_own_hours`: host with Mon 14:00–16:00, 30-min type → Monday slots `[14:00, 14:30, 15:00, 15:30]`.
  - `test_a_my_day_block_hides_its_time`: block 14:30–15:00 → 14:30 absent.
  - `test_a_bookings_buffer_also_hides_the_next_slot`: booking 14:00–14:30 with 15-min buffer → 14:30 absent, 15:00 present.
  - `test_a_holiday_has_no_slots` / `test_approved_leave_has_no_slots` (skip when hrms absent).
  - `test_a_synced_google_event_hides_its_time`.
  - `test_minimum_notice_and_days_ahead_are_respected`.
  - `test_the_daily_cap_closes_the_day_for_that_host`.
  - `test_group_slots_are_the_union_of_hosts`: two hosts, different hours → union, each start lists who is free.
  - `test_no_hosts_means_no_slots` (Review Focus 4).
  - `test_slots_are_returned_in_utc` (Review Focus 2): `to_utc_iso(datetime(2026,12,4,11,0))` on an Asia/Kolkata site is `"2026-12-04T05:30:00Z"`; round-trips through `from_utc_iso`.
- [ ] **Step 2: Run** → fail. **Step 3: Implement.** **Step 4: Run** → pass.
- [ ] **Step 5: Commit** `feat(booking): live availability from hours, leave, My Day and Google`.

### Task 3: Choosing the host

**Files:** Create `ob_revops/sales/hosts.py`, `ob_revops/tests/test_sales_booking_hosts.py`

**Interfaces:**
- Consumes: `availability.slots_for_type`.
- Produces: `choose_host(meeting_type, start, existing_owner=None) -> str | None` — None when nobody is free at `start`.

- [ ] **Step 1: Failing tests:**
  - `test_one_person_is_always_that_host`.
  - `test_group_takes_the_first_free_host_in_order`: hosts [A, B], A busy → B; both free → A.
  - `test_round_robin_takes_the_host_with_fewest_recent_bookings`: A has 2 bookings in 30 days, B has 1 → B; bookings older than 30 days and Cancelled ones don't count.
  - `test_round_robin_tie_goes_to_least_recently_booked`.
  - `test_existing_owner_presents_when_a_free_host`: owner B, mode round robin, B free → B even if A has fewer bookings.
  - `test_existing_owner_not_a_host_falls_back_to_the_mode`.
- [ ] **Steps 2–4:** run (fail) → implement → run (pass).
- [ ] **Step 5: Commit** `feat(booking): owner-first, group and round robin host choice`.

### Task 4: Booking a slot

**Files:**
- Create: `ob_revops/sales/bookings.py`, `ob_revops/tests/test_sales_booking_book.py`
- Modify: `ob_revops/api/my_day.py` (`BLOCK_DOCTYPES` += `"Booking"`, `is_mine` for Booking = user in attendees, `record_title` for Booking = `"<type title> · <company or visitor>"`; `crm_tasks()` excludes tasks whose name is a Booking's `crm_task`), `ob_revops/hook_parts/sales.py` (OB Time Entry `before_save` and `on_trash` → `bookings.guard_block`)

**Interfaces:**
- Consumes: Tasks 1–3; `create_inbound_lead`; `sales.stages.advance_to(deal, stage)`; `sales.system.as_system()`.
- Produces:
  - `book(meeting_type, start, visitor, touch=None, consent=0, answers=None, reference=None, time_zone=None) -> Document` (Booking). `visitor` = `{"name", "email", "mobile", "company"}`; `reference` = `(doctype, name)` from a per-lead link. Locks with `frappe.db.get_value("Meeting Type", name, "name", for_update=True)` before re-checking the slot.
  - `place_blocks(booking) -> list[str]`, `remove_blocks(booking) -> None`, `guard_block(doc, method=None)` (raises unless `doc.flags.from_booking`).
  - Stage move unchanged from today's `_move`: lead New/Attempting Contact → Connected + `lead_temperature="Hot"`; deal → `advance_to(deal, "Demo / Process Audit")`.

- [ ] **Step 1: Failing tests:**
  - `test_a_new_visitor_becomes_a_lead_with_source_and_campaign`: touch `{"utm_source": "linkedin", "utm_medium": "social", "utm_campaign": <campaign>}` → one new CRM Lead, `source` LinkedIn Organic, `campaign` set, `offer` = type's offer, booking `reference_name` = lead.
  - `test_existing_lead_is_reused_and_owner_presents` (Review Focus 5).
  - `test_a_lead_without_owner_gets_the_host`.
  - `test_booking_makes_a_demo_task_for_the_host`: `task_type == "Demo"`, `assigned_to == host`, `due_date == start`.
  - `test_every_attendee_gets_a_block_and_the_task_is_not_a_waiting_card`: host + also-invite user each have one OB Time Entry referencing the Booking; host's `my_day.waiting(...)["crm_tasks"]` lacks the task.
  - `test_two_bookings_for_one_slot_leave_one` (Review Focus 1): single-host type, two `book` calls for the same start → second raises `frappe.ValidationError` with "That time was just taken. Pick another one."
  - `test_a_booking_block_cannot_be_moved_on_my_day` (Review Focus 3): changing `from_time` on the host's block via ob_projects' move endpoint raises with "Reschedule from Demos so the visitor is told".
  - `test_a_per_lead_link_books_against_that_deal_and_moves_its_stage`.
- [ ] **Steps 2–4:** run → implement → run.
- [ ] **Step 5: Run neighbours:** `test_my_day`, `test_tasks_calls`, `test_sales_booking` → pass.
- [ ] **Step 6: Commit** `feat(booking): booking creates the lead, demo task and My Day blocks`.

### Task 5: Calendar event and Meet link

**Files:** Modify `ob_revops/tasks/calendar.py`; Test `ob_revops/tests/test_sales_booking_calendar.py`

**Interfaces:**
- Consumes: Booking via `frappe.db.get_value("Booking", {"crm_task": task.name}, ...)`.
- Produces: for a booking's task, the Event uses the booking's `ends_on`, `event_participants` for each attendee (User) and the visitor (email), `add_video_conferencing=1` when location is Google Meet and the host has a pushing Google Calendar; after sync, `google_meet_link` copied to `Booking.meet_link` (Event `on_update`). Location other than Meet → `location_detail` in the Event description. `event_on_update` on a booking's Event with a new `starts_on` calls `bookings.reschedule(booking, starts_on, by="calendar")` (Task 6).

- [ ] **Step 1: Failing tests:** `test_a_booking_event_lasts_the_booking`, `test_a_booking_event_invites_attendees_and_visitor`, `test_meet_is_requested_only_for_google_meet_types`, `test_meet_link_lands_on_the_booking`, `test_moving_the_event_in_google_reschedules_the_booking` (Review Focus 3; patch the email sender and assert it was called).
- [ ] **Steps 2–4**, then run `test_tasks_calendar` → pass.
- [ ] **Step 5: Commit** `feat(booking): booking events carry attendees and a Meet link`.

### Task 6: Reschedule, cancel, outcomes, add person

**Files:** Modify `ob_revops/sales/bookings.py`; Test `ob_revops/tests/test_sales_booking_changes.py`

**Interfaces:**
- Produces:
  - `reschedule(booking, start, by="host"|"visitor"|"calendar") -> Document` — re-checks the slot for the current host (host change only if they are no longer free: `choose_host` again); moves blocks (`flags.from_booking`), task `due_date`, Event; status Rescheduled; resets `sent_*`; calls `booking_mail.send_changed(booking, "rescheduled")` (Task 7).
  - `cancel(booking, by, reason=None)` — status Cancelled; removes blocks unless the day is on a submitted timesheet; task status Canceled; Event Cancelled; `send_changed(booking, "cancelled")`.
  - `mark_outcome(booking, outcome: "Held"|"No-show")` — only after `starts_on`; Held → task Done with outcome "Done" and the same stage move as at booking where it hasn't happened yet (spec: Held moves the lead/deal); No-show → task stays open, outcome "No Answer".
  - `add_person(booking, user)` — attendee row (role Added), block, Event participant, invite email to them.

- [ ] **Step 1: Failing tests:** `test_reschedule_moves_blocks_task_and_event`, `test_reschedule_to_a_taken_time_is_refused`, `test_cancel_frees_the_slot`, `test_outcome_before_the_meeting_is_refused`, `test_held_closes_the_demo_task`, `test_no_show_keeps_the_block`, `test_an_added_person_gets_a_block_but_slots_are_unchanged`.
- [ ] **Steps 2–4.** **Step 5: Commit** `feat(booking): reschedule, cancel, held/no-show and added people`.

### Task 7: Emails, invite file, reminders, host alerts

**Files:** Create `ob_revops/sales/booking_mail.py`, templates `ob_revops/templates/emails/booking_confirmed.html`, `booking_changed.html`, `booking_reminder.html`; Modify `ob_revops/hook_parts/sales.py` (cron `*/5 * * * *` → `booking_mail.send_due_reminders`); Test `ob_revops/tests/test_sales_booking_mail.py`

**Interfaces:**
- Produces: `ics(booking, method="REQUEST"|"CANCEL") -> str` (UID `booking-<name>@<site>`, DTSTART/DTEND in UTC, ORGANIZER host, ATTENDEEs, location = Meet link or location detail, SEQUENCE increases on each change); `send_confirmation(booking)`; `send_changed(booking, kind)`; `send_due_reminders(now=None)`; `public_url(path) -> str` (from `booking_public_base_url`).
- Visitor emails via `frappe.sendmail(..., attachments=[{"fname": "invite.ics", "fcontent": ...}], sender_full_name=f"{host_name} from Onebook")`; host/attendee alerts via `tasks.notify.notify(user, text, reference_doctype, reference_name, about_doctype="Booking", about_name=booking.name, kind="Booking", email_subject=..., email_body=...)`.

- [ ] **Step 1: Failing tests:** `test_confirmation_carries_ics_meet_and_manage_link`, `test_visitor_email_uses_visitor_time_zone` (Review Focus 2: Europe/Copenhagen visitor, 11:00 IST → "06:30"), `test_ics_cancel_has_higher_sequence`, `test_reminders_go_once_at_24h_1h_and_15m` (fixed `now`; run twice → each sent once; switches respected), `test_cancelled_bookings_get_no_reminders`, `test_the_morning_digest_lists_the_days_demos` (booking blocks appear through `reminders.digest_for`), `test_host_is_alerted_on_new_reschedule_and_cancel`, `test_links_use_the_public_base_url`.
- [ ] **Steps 2–4.** **Step 5: Commit** `feat(booking): confirmation, change and reminder emails with invite file`.

### Task 8: Public page and manage page

**Files:**
- Create: `ob_revops/sales/booking_page.py`, `ob_revops/www/book.html`, `book.py`, `ob_revops/www/book_manage.html`, `book_manage.py`, `ob_revops/public/images/onebook-logo.svg` (from onebook.app's header), `ob_revops/tests/test_sales_booking_page.py`
- Modify: `ob_revops/hooks.py` (`website_route_rules = [{"from_route": "/book/manage", "to_route": "book_manage"}, {"from_route": "/book/<slug>", "to_route": "book"}]`), `ob_revops/sales/booking.py` (`get_booking_link` → `public_url(f"/book/{default_slug}?k={key}")`; `www/book-demo.py` context redirects to the new URL keeping `k`)

**Interfaces:**
- Produces (all `allow_guest=True`, `@rate_limit` like today's endpoints):
  - `get_page(slug, k=None) -> dict` — `{"type": {title, minutes, location, headline, pitch, bullets, testimonial, ask_*}, "hosts": [first names], "open": bool, "days": [{"date": "YYYY-MM-DD", "slots": [utc_iso]}]}`; with `k`, `days` come from the owner-first rule.
  - `book(slug, start, name, email, mobile, company, consent, time_zone, answers=None, touch=None, k=None, website=None)` — `website` is the honeypot (non-empty → pretend success, create nothing); returns `{"booking": manage_token, "start": utc_iso, "meet_link"}`.
  - `get_manage(t) -> dict`, `reschedule(t, start)`, `cancel(t, reason=None)`.
- Page: design C (`.superpowers` mockup "C"): Geist font, black on white, gradient blue button `#3b6cf6 → #1d4ed8`, dark brand panel left, booking card right; brand panel hidden when `window.self !== window.top` or `?embed=1`; posts `{"type": "onebook-booking-height", "height": n}` to the parent on resize; visitor time zone from `Intl.DateTimeFormat().resolvedOptions().timeZone`, changeable; consent checkbox with the website forms' wording; touch from `ob_capture.js` / URL UTM params.
- `book.py` sets `Content-Security-Policy: frame-ancestors 'self' <embed_domains>` on the response.

- [ ] **Step 1: Failing tests:** `test_page_lists_days_and_utc_slots`, `test_page_for_a_type_without_hosts_says_closed` (Review Focus 4), `test_guest_booking_creates_booking_and_returns_token`, `test_honeypot_creates_nothing`, `test_invalid_email_is_refused`, `test_manage_token_reschedules_and_cancels`, `test_wrong_token_is_not_found`, `test_old_book_demo_link_redirects_with_its_key`, `test_frame_ancestors_lists_the_embed_domains`.
- [ ] **Steps 2–4.**
- [ ] **Step 5: Browser check** on `http://project.localhost:8002/book/free-process-audit` (after giving the seeded type a host): full page, `?embed=1` compact, a booking end to end, manage link reschedule. Phone width 390px has no horizontal scroll.
- [ ] **Step 6: Commit** `feat(booking): branded public booking and manage pages`.

### Task 9: Meeting Types settings pane and host hours

**Files:**
- Create: `crm_ui/pages/meeting_types.json` (`{"label": "Meeting Types", "icon": "calendar-cog", "route": "Meeting Types", "path": "/meeting-types", "component": "sales/MeetingTypes.vue", "order": 72, "sidebar": false, "settings": true, "roles": ["System Manager", "Sales Manager"]}`), `crm_ui/src/revops/sales/MeetingTypes.vue`, `ob_revops/tests/test_sales_booking_settings.py`
- Modify: `ob_revops/sales/demos.py` (create), `ob_revops/foundations/team.py`, `crm_ui/src/revops/foundations/TeamSetup.vue`

**Interfaces:**
- Produces: `demos.get_meeting_types() -> list[dict]`, `demos.save_meeting_type(values, name=None) -> str` (Sales/System Manager only), `demos.embed_snippet(slug) -> str` (iframe + 6-line resize listener using `public_url`); `team.get_host_hours(user) -> list[dict]`, `team.save_host_hours(user, days)`.
- Pane: list of types (title, mode, hosts, active, copy link, copy link with UTM, copy embed code) and an editor with the Task 1 fields grouped: Basics · Hosts · Availability · Location · Questions · Page text · Reminders · Embedding.

- [ ] **Step 1: Failing tests:** `test_a_sales_user_cannot_save_meeting_types`, `test_saving_hosts_keeps_their_order`, `test_embed_snippet_uses_the_public_url`, `test_host_hours_round_trip`.
- [ ] **Steps 2–4.** **Step 5:** `tools/locked bench build --app ob_revops` → "done"; browser check of the pane in CRM Settings and hours on Team Setup.
- [ ] **Step 6: Commit** `feat(booking): meeting types in CRM settings and host hours on Team Setup`.

### Task 10: Demos page

**Files:**
- Create: `crm_ui/pages/demos.json` (`{"label": "Demos", "icon": "calendar-days", "route": "Demos", "path": "/demos/:booking?", "component": "sales/Demos.vue", "order": 25}`), `crm_ui/src/revops/sales/Demos.vue`, `ob_revops/tests/test_sales_booking_demos.py`
- Modify: `ob_revops/sales/demos.py`; `ob_revops/hook_parts/sales.py` (`permission_query_conditions` and `has_permission` for Booking: Sales User sees bookings where they are an attendee; Sales Manager all)

**Interfaces:**
- Produces: `demos.get_bookings(start, end, host=None, view="week"|"list", bucket=None) -> list[dict]` (name, type title, starts/ends, status, host, attendees, visitor, company, reference, meet_link, route); `demos.act(name, action, **kwargs)` dispatching to Task 6 (`reschedule`, `cancel`, `held`, `no_show`, `add_person`, `send_reschedule_link`).
- Page: header with week arrows, host filter, Week/List tabs (CRM's `TabButtons`); week grid by day with blocks per booking (Join Meet); list buckets Upcoming · Today · Past · Cancelled; row/detail actions above.

- [ ] **Step 1: Failing tests:** `test_a_sales_user_sees_only_bookings_they_attend`, `test_a_manager_sees_all`, `test_list_buckets_split_by_time_and_status`, `test_act_dispatches_and_checks_permission`.
- [ ] **Steps 2–4.** **Step 5:** build, then browser check with seeded bookings for Harris (as in the call-log sample data).
- [ ] **Step 6: Commit** `feat(booking): Demos page in the CRM sidebar`.

### Task 11: Docs, full suite, branch

**Files:** Modify `CLAUDE.md` (a "Demo booking" paragraph under Native first: doctypes, owner-first + modes, availability sources, public address, Next.js rewrite), `docs/ROADMAP.md` (book-a-demo ✅), create `docs/BOOKING_WEBSITE.md` (Next.js `rewrites()` entry for `/book/:path*` → `https://atom.onebook.app/book/:path*` plus the page's `/assets/ob_revops/*` and `/api/method/ob_revops.sales.booking_page.*`; the embed snippet; removing the Calendly iframe).

- [ ] **Step 1:** Write the docs.
- [ ] **Step 2:** Full suite `tools/locked bench --site project-test.localhost run-tests --app ob_revops` → OK (≈410 + new).
- [ ] **Step 3:** `tools/locked bench build --app ob_revops` → done.
- [ ] **Step 4: Commit** `docs(booking): CLAUDE.md, roadmap and website rewrite guide`; push branch `feat/demo-booking`, open a PR into `dev`.
