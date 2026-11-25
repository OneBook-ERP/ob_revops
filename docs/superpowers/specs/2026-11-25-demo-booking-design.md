# Demo booking: replacing Calendly

Date: 2026-11-25 · Status: approved (approach 1; host = existing owner first; public address onebook.app/book)

## Why

onebook.app embeds a Calendly iframe (`calendly.com/sharaj-onebook/30min`,
labelled "Free Process Audit" / "Book Strategy Call") and the same link is shared
on social media. People who book are mostly new: they are not leads yet, nothing
reaches CRM, the source of the booking is lost, and Calendly (one person's
account) sends the meeting link and emails.

Replacing it puts every booking in CRM as a lead with its channel and campaign,
on the presenter's My Day and timesheet, with the demo funnel (booked → held →
no-show) measurable, and lets a team take the meetings instead of one person.

## Goals

- A branded public booking page that replaces the Calendly iframe and link 1:1:
  the website swaps one URL.
- Meeting types configured in CRM Settings, Calendly-style.
- Host modes per meeting type: **one person**, **group** (first free member, in
  list order), **round robin** (fair turns among free members); plus an
  **also-invite** list of extra people on every booking, and the ability to add
  people to a single booking.
- Slots offered only when the host is actually free: working hours, holidays and
  leave, My Day, Google Calendar, buffers, notice, daily cap.
- Each booking: finds or creates the lead with source/campaign/consent, a Demo
  CRM Task, My Day blocks, a calendar event with a Google Meet link, emails with
  an invite file, reminders, reschedule and cancel.
- A **Demos** page in the CRM sidebar listing every booking, by week and as a
  list, with Held / No-show.
- Host notifications the way task and lead reminders work today.

## Non-goals (this round)

- WhatsApp reminders (needs a Meta-approved template; later, via onechat).
- Routing by rule (country, ICP); round robin covers it until volume needs it.
- Collective meetings where every host must be free.
- Paid bookings, recurring meetings, polls.
- A native booking UI drawn by the Next.js site (the endpoints allow it later).

## Anti-goals

- A booking that never reaches CRM, or reaches it as a duplicate lead.
- A visitor shown a time that isn't free, or not told when it moves.
- A demo time that can be changed on My Day without the visitor knowing.
- A page that looks like a Frappe form rather than onebook.app.

## Constraints

- Lives in ob_revops; never edits `apps/crm`; ob_projects learns nothing about
  bookings (CLAUDE.md). CRM UI changes go through `crm_ui` pages / anchored edits.
- Settings belong to CRM's Settings (RevOps group); meeting types are a list, so
  their own doctype, edited from a RevOps settings pane.
- Leads enter through `marketing.capture.create_inbound_lead` (matching existing
  people on mobile/email, channel, campaign, offer, touch, consent), the path
  every web form uses.
- India's DPDP Act: the form carries the same marketing-consent wording as the
  website forms.
- atom: installing this is a data change on live CRM; it needs the user's
  go-ahead (CLAUDE.md working habits).

## Approaches considered

1. **Own Meeting Type + Booking doctypes (chosen).** Calendly's real shape:
   booking states, reschedule, fairness and no-show rates are data. The booking
   still produces CRM Task, My Day blocks and a calendar Event, so the rest of
   CRM keeps working. Most to build.
2. **CRM Task only**, meeting types as a child table on FCRM Settings. Fewer
   doctypes, but Task statuses can't express rescheduled / no-show, and demo-only
   fields land on every task. Fine for a week, painful for reporting.
3. Ruled out: **ERPNext Appointment Booking** (one global duration and agent
   list, no types, no time zones, no reschedule, links ERPNext Lead not CRM
   Lead); **self-hosted Cal.com** (another server, availability outside My Day,
   everything synced back).

## Design

### Meeting Type (doctype, edited in Settings → RevOps → Meeting Types)

| Field | Notes |
|---|---|
| Title, slug, active | Slug is the public URL: `/book/<slug>` |
| Length, buffer after (min) | Buffer blocks time after the meeting, not shown to the visitor |
| Host mode | One person · Group · Round robin |
| Hosts (table: user, order) | One row for "one person" |
| Also invite (table: user) | Added to every booking; their calendar does not limit slots |
| Minimum notice (h), days ahead, max per host per day | Defaults from today's booking settings |
| Location | Google Meet (auto) · Phone (we call the visitor's mobile) · Office (address text) · Fixed link (URL) |
| Visitor questions | Fixed: name, work email, mobile, company (required). Optional switches: staff size, current system, "anything to prepare?" |
| Page text | Headline, short pitch, bullets, testimonial line (design C's brand panel) |
| On booking: lead stage | Defaults to today's behaviour: New/Attempting → Connected, temperature Hot; deals → Demo / Process Audit |
| Reminders | Visitor: 24 h and 1 h before (switches). Host: 15 min before (switch) |
| Allowed embedding sites | e.g. `onebook.app`; sent as `frame-ancestors` |

Seeded on migrate, only when none exists: **"Free Process Audit", 30 min, Round
robin**, hosts empty (the page shows "not taking bookings" until hosts are set),
values from today's `booking_*` settings. Those settings stay as the site default
working hours.

### Host working hours

Each host's weekly hours (per weekday: from–to, or off), set once on Team Setup;
empty means the site default (today's `booking_day_start/end/working_days`).

### Availability

For a host on a day:
working hours − holidays (Employee's holiday list) − approved leave (HRMS Leave
Application, when HRMS is installed) − My Day blocks (+ buffer after each
booking) − Google Calendar busy times (when the host has connected Google
Calendar) − days on a submitted timesheet; then minimum notice, days ahead and
the daily cap per host.

Slots step by the meeting length from the start of working hours. For group and
round robin the visitor sees the union of all hosts' slots. Availability is
computed live (no stored calendar) and re-checked inside the booking transaction.

### Choosing the host

- **Existing lead first (decided):** when the visitor matches an existing lead or
  deal whose owner is a host of this meeting type and free at the chosen time, the
  owner presents. Otherwise the host mode below picks. The slots shown are still
  the union for the type, so the visitor never sees fewer times.
- One person: that host.
- Group: the first host in list order who is free at that time.
- Round robin: among hosts free at that time, the fewest bookings of this type in
  the last 30 days (not cancelled); ties go to whoever was booked least recently.

### Booking (doctype)

Meeting type, start/end (site time zone), visitor name/email/mobile/company and
answers, visitor time zone, host, attendees (host + also-invite + added people),
status (Booked · Rescheduled · Cancelled · Held · No-show), lead or deal, CRM
Task, calendar Event, Meet link, manage token (unguessable, for the visitor's
reschedule/cancel page), touch data (UTM, referrer, landing page), consent.

### What a booking creates

1. **Lead** via `create_inbound_lead` (matches an existing lead by mobile/email;
   channel from UTM/referrer, else Website – Unattributed; offer from the meeting
   type, e.g. Process Audit; consent). A per-lead link (`?k=` from "Copy demo
   booking link") books against that lead or deal and its owner instead.
2. **Lead owner**: if the lead has none, the host.
3. **CRM Task** (type Demo, assigned to the host, due at the start) for the lead's
   history and the overdue alert.
4. **My Day block** (OB Time Entry) for each attendee, referencing the Booking,
   title "<Meeting type> · <company>". `my_day.block_before_insert` accepts
   Booking references for attendees. The Demo task does not also appear as a
   card waiting to be scheduled.
5. **Calendar Event** for the host with attendees as participants, through the
   existing `tasks/calendar.py` path; Google Meet link via the Event's video
   conferencing when the host has Google Calendar connected, else the meeting
   type's location.
6. **Stage move** as configured.

### Reschedule, cancel, outcomes

- Visitor: a manage page (`/book/manage?t=<token>`) to pick a new time or cancel.
- Host: same actions from the Demos page.
- Reschedule moves blocks, task due time and Event, then emails everyone. Cancel
  removes blocks (unless the day is on a submitted timesheet), cancels the task
  and Event, and emails everyone.
- Moving or deleting a booking's block on My Day is refused ("Reschedule from
  Demos so the visitor is told"), via an OB Time Entry hook in ob_revops.
- After the start time the host marks **Held** or **No-show** (Demos page or the
  block). Held closes the Demo task as Done and moves the lead/deal as today's
  booking does. No-show keeps the block and offers "Send reschedule link".

### Public page (design C)

- Server-rendered www page (like today's `/book-demo`), plain JS, Geist, black on
  white, blue gradient button, Onebook logo; the Calendly-replacement layout
  chosen as **C**: dark brand panel (headline, pitch, bullets, testimonial) beside
  the booking card.
- Inside an iframe, or with `?embed=1`, the brand panel is hidden and only the
  compact card shows (design B). The page posts its height to the parent so the
  website can size the iframe; a two-line embed snippet is shown in Settings.
- Steps: pick day and time (in the visitor's time zone, detected and changeable)
  → details + consent → confirmation with "Add to calendar" and the Meet link.
- Old `/book-demo?k=` links keep working (redirect to the default type with `k`).
- **Public address (decided): `onebook.app/book/<slug>`.** The Next.js site
  passes `/book/*` (and the page's own assets and endpoints) through to atom, as
  the website forms already reach CRM; links on social media and in emails use
  that address. The page also answers on `atom.onebook.app/book/<slug>`, which
  is what the iframe can load until the website rewrite is live. A setting holds
  the public base URL used in emails and the "copy link" buttons.
- Guest endpoints rate-limited per IP (as today) plus a honeypot field.

### Demos page (CRM sidebar)

New sidebar page **Demos**: week view (all hosts or one) and a list (Upcoming ·
Today · Past · Cancelled) with visitor, company, type, host, status, lead link,
Join Meet. Actions: reschedule, cancel, add person, mark Held / No-show, send
reschedule link. Sales Users see bookings they host or attend; Sales Managers see
all.

### Notifications and emails

- Host and attendees (in-app + email via `tasks.notify.notify`): new booking,
  rescheduled, cancelled; in-app 15 minutes before; demos in the morning digest.
- Visitor (email from the site's default outgoing account): confirmation with an
  `.ics` invite, Meet link and manage link; reminders 24 h and 1 h before;
  reschedule and cancel confirmations. All times in the visitor's time zone.
- One scheduler job (every 5 minutes) sends due reminders; each reminder is sent
  once per booking (sent flags on the Booking).

### Permissions

Meeting Type: Sales Manager and System Manager edit; Sales Users read. Booking:
as the Demos page above; guests only through the whitelisted page endpoints and
the manage token. Custom DocPerms in `foundations/permissions.py` like the other
RevOps doctypes.

## Left to the builder

Doctype field names and layout; the exact Demos page components (reusing CRM's
list and LayoutHeader); email template wording within the brand; how the iframe
detection and height message are coded; the reminder job's batching; whether the
Meet link is fetched synchronously or by a short background job after the Event
syncs; test structure (behaviour-named tests, `project-test.localhost` only).

## Calls made in this document (check these)

- Round robin fairness = fewest bookings of that type in 30 days, ties by least
  recent.
- Group = first free host in list order.
- Also-invite and added people never narrow slots.
- No-show keeps the block (time was reserved).
- Demo task stays in CRM history but isn't a separate My Day card.
- Seeded type is "Free Process Audit, 30 min, round robin" with no hosts until set.
- Sidebar page named **Demos**.
- Leave from HRMS only when HRMS is installed.
- Google Calendar busy times come from Frappe's own Google Calendar sync (the
  host's synced Events), not a separate Google API call; a host who hasn't
  connected Google is planned on My Day alone.
- Ad-platform conversions stay as today (the Demo event fires when a deal reaches
  Demo / Process Audit); a Held booking on a lead doesn't add a new event.
- Emails to the visitor come from the site's outgoing account, named
  "<host> from Onebook".
