# CRM My Day — design

Date: 2026-10-08 · Status: implemented 2026-10-08

**Revision during implementation:** at the user's request the page lives inside
CRM itself — sidebar item after Dashboard, route `/crm/my-day` — instead of a
standalone `/revops` page. ob_revops overrides CRM's `/crm` www page with a build
of CRM's own frontend plus anchored edits (`crm_ui/build.mjs`); the user-menu
link was retired. The Frontend section below describes the superseded
standalone build.

## Intent

Salespeople at OneBook should plan and log their day the way delivery staff
already do in ob_projects My Day — a column of work waiting for a time, an hourly
timeline to drag it onto, and a day submitted as a timesheet — but over the work
a salesperson actually has: CRM tasks, follow-ups, new leads, closing deals, and
the internal sales and marketing tasks that live in ob_projects.

What the user asked for, in their words: "like my day in ob projects add the same
in crm", meaning the full ob_projects behaviour, time-blocking and timesheet
included. They chose a **separate, CRM-styled page** (option B) over folding CRM
work into ob_projects' own My Day.

Success: a salesperson opens My Day from CRM's menu, sees everything they owe
today in one column, books it onto the timeline, ticks off CRM tasks, opens any
lead or deal in `/crm` in one click, and submits the day as a timesheet.

## Decisions

- **Separate page, shared hours.** `/revops/my-day` in ob_revops. It reads and
  writes the same `OB Time Entry` blocks and the same daily Timesheet as
  ob_projects My Day. One day, one timesheet: submitting from either page locks
  the day on both.
- **ob_revops now requires ob_projects** (`required_apps = ["crm",
  "ob_projects"]`). Blocks, block editing, conflict retry and timesheet
  submission are reused, not copied.
- **ob_projects is not changed.** ob_revops adds the fields it needs to
  `OB Time Entry` as custom fields it owns. ob_projects still knows nothing of CRM;
  in its My Day a CRM block shows as untasked time under its title.
- **CRM-native look.** The frontend uses frappe-ui `1.0.0-beta.29`, the version
  `apps/crm/frontend` pins, not ob_projects' `0.1.278`.

## The page

Same layout as ob_projects My Day (`ob_projects/frontend/src/pages/MyDay.vue`):

- **Header:** "My Day", date subtitle with block count and hours logged;
  previous / today / next day; **Log time** (untasked block); **Submit day ·
  Xh**; a "← CRM" link to `/crm`.
- **Left column**, groups in this order, each with a count, empty groups hidden:
  1. **Carried over** — open items whose blocks are all on earlier days.
  2. **CRM tasks** — CRM Tasks assigned to me, status not Done/Canceled, by due
     date; overdue flagged. A tick box marks the task Done.
  3. **Follow-ups** — my leads in an On Hold status (Nurture) with `revisit_on`
     ≤ the day, and my deals in an On Hold status (Stalled) with `follow_up_on`
     ≤ the day.
  4. **New leads to contact** — my leads in an Open-type status (New, Attempting
     Contact), newest first.
  5. **Closing soon** — my deals in Open/Ongoing statuses with
     `expected_closure_date` within the closing window (default 14 days).
  6. **Internal tasks** — ERPNext Tasks assigned to me (open ToDo) in projects
     with `engagement = Internal`, not in a done `cycle_status`.
- **Timeline:** 07:00–21:00, 64px per hour, now-line, drag a card on to book it
  (default length: CRM task / follow-up / new lead 30 min, closing deal 60 min,
  internal task by its Task Size or 60 min), drag a block back to unbook, resize,
  split. Overlapping blocks share the row in lanes, as in ob_projects.
- **Opening an item:** leads → `/crm/leads/<name>`, deals → `/crm/deals/<name>`,
  a CRM task → its lead or deal (or the CRM Tasks list if it has none),
  internal tasks → `/ob-projects/?task=<name>`.

"Mine" means: lead `lead_owner`, deal `deal_owner`, CRM Task `assigned_to`,
ERPNext Task an open ToDo for me.

### When an item leaves the column

An item is listed while it is open and has no block on or after the day being
viewed. It leaves for good when its own state moves on — task Done/Canceled,
lead past Attempting Contact, revisit or follow-up date moved beyond the day,
deal Won/Lost or its closure date outside the window. Carried over = open, has
blocks, all of them before the day.

## Data

Custom fields on `OB Time Entry`, owned by ob_revops (`custom_fields.py`):

| Field | Type | Purpose |
|---|---|---|
| `reference_doctype` | Link → DocType | `CRM Lead`, `CRM Deal` or `CRM Task` |
| `reference_name` | Dynamic Link | the record the time was spent on |

An internal-task block keeps using ob_projects' own `task` field, created through
`ob_projects.api.blocks.create_block`, so ob_projects' plan-sync and assignment
rules still apply to it.

Settings, on the FCRM Settings RevOps tab:

| Field | Default |
|---|---|
| `crm_activity_type` — activity type for CRM time on the timesheet | "Sales" (created if missing) |
| `closing_window_days` | 14 |

A CRM block becomes a timesheet row with that activity type, no project, not
billable — set on the block's `activity_type` when it is created, so
ob_projects' `submit_day` needs no change.

## Server

`ob_revops/api/my_day.py`, all `@frappe.whitelist()`:

- `get_day(date)` → `{blocks, groups: {carried_over, crm_tasks, follow_ups,
  new_leads, closing_soon, internal_tasks}, settings}`. Blocks come from
  `ob_projects.api.blocks.blocks_for` plus the reference fields; each card carries
  `kind`, `doctype`, `name`, `title`, `subtitle`, a due/date chip and the
  minutes it books.
- `schedule(doctype, name, from_time, to_time)` → for `Task`, delegates to
  `ob_projects.api.blocks.create_block(task=…)`; for CRM records, checks the
  record is mine and the day is open (`ob_projects.api.blocks.assert_day_open`),
  then inserts an `OB Time Entry` with title, reference and the CRM activity
  type. Wrapped in ob_projects' `@retry_on_conflict`.
- `complete_crm_task(name)` → sets a CRM Task I'm assigned to Done.

Reused unchanged from ob_projects, called by the frontend directly:
`blocks.move_block`, `blocks.split_block`, `blocks.delete_block`,
`blocks.describe_block`, `timesheets.get_day`, `timesheets.submit_day`.

Access: every endpoint runs ob_projects' `assert_internal` (Employee record or
System Manager), and writing blocks needs the `Projects User` role
(`OB Time Entry` grants create to Projects User, own rows only). So a
salesperson using My Day needs an Employee record and the Projects User role on
top of Sales User. Without them the page shows the server's message instead of
the day. Submit day additionally needs the Employee record (ob_projects'
`submit_day`).

## Frontend

`apps/ob_revops/frontend/` — Vue 3 + Vite + frappe-ui `1.0.0-beta.29` +
Tailwind, served at `/revops/<path>` through `website_route_rules` and
`ob_revops/www/revops.{html,py}` (boot context: csrf token, session user), the
pattern ob_projects uses. Router: `/revops/my-day` (home redirects there).
Build output git-ignored; `yarn build` required after changes.

Ported from ob_projects rather than imported (separate build): the timeline
geometry, lane layout, drag/drop and the block resize composable. Kept small and
in their own files (`composables/useTimeline.js`, `useBlockResize.js`).

CRM's user menu gets a "My Day" item (route `/revops/my-day`) through CRM's own
`standard_dropdown_items` hook, which CRM syncs into FCRM Settings →
`dropdown_items` on every migrate. The item is declared non-standard
(`is_standard: 0`) so CRM's menu opens its route instead of looking for a
built-in handler.

## Errors

- Submitted day: column and timeline read-only, banner names the timesheet.
- No Employee record or no Projects User role: the page shows the server's
  "Only team members can do this." / permission message instead of the day.
- Write conflicts (MariaDB 1020): ob_projects' retry on the server; the
  frontend serialises writes per block.
- A record that stops being mine or is deleted while booked: the block stays
  (it is history) and shows its stored title.

## Testing

Server, `bench --site project-test.localhost run-tests --app ob_revops`:

- each group: a qualifying record is listed; one that is not mine, done, dated
  later, or already booked on/after the day is not
- carried over: blocks only before the day → listed; a block today → not
- `schedule` on a lead creates a block with the reference and the CRM activity
  type; on a lead that is not mine it refuses; on a submitted day it refuses
- `schedule` on an internal Task goes through ob_projects (task set, plan synced)
- a CRM block becomes a Sales row in `timesheets.get_day`
- `complete_crm_task` marks Done; refuses a task that is not mine

Frontend: production build, then a click-through on `project.localhost` with the
sample data — book, move, resize, split, unbook, tick a task, open a lead, submit.

## Out of scope

Reminders/notifications, calendar sync, team view of other people's days,
call logging from the page, mobile layout beyond what the grid gives for free.
