# Working in this repo

OB RevOps is OneBook's marketing and sales operations layer on top of Frappe CRM.
OneBook sells managed ERPNext implementation and hosting (B2B SaaS), so a deal is a
one-time implementation fee plus recurring hosting, and the funnel is long and
mostly human. This app exists to make that funnel measurable: a clean lead model,
attribution on every lead, ad and organic spend in the same database, and the
metrics built from them (CPL, cost per demo, CAC, payback, velocity).

Step 1 (capture: fields, records, rules, mapping) is built and installed on
`project.localhost` and `project-test.localhost` — **not on atom**. This file
records the decisions, the facts about the live data that drove them, and how the
code carries them. Keep it current — when a decision changes, change it here.

## The shape of it

| What | Where |
|---|---|
| The model as data | `ob_revops/defaults.py` — statuses, sources, offers, lost reasons, ICP seed rules, and the `*_MAP` tables from old names to new. Change the model here, nowhere else |
| Fields on other apps' doctypes | `ob_revops/custom_fields.py` — CRM Lead, CRM Deal, CRM Lead Source, UTM Campaign, FCRM Settings |
| Install / migrate | `ob_revops/setup.py` — `after_install` and `after_migrate`; `apply_model` (one-time mapping), `seed_settings`, `ensure_layouts` |
| Data rules | `ob_revops/rules.py`, wired by `doc_events` on CRM Lead and CRM Deal |
| Own doctypes | `Lead Offer`, `RevOps ICP Rule` (child of FCRM Settings) |
| One-time patch | `patches/apply_revops_model.py` |
| My Day API | `ob_revops/api/my_day.py` — `get_day`, `schedule`, `complete_crm_task` |
| CRM override | `crm_ui/build.mjs` + `crm_ui/src/revops/` — builds CRM's frontend with My Day into `ob_revops/www/crm.html` |

**ob_revops overrides CRM's `/crm` page.** Frappe serves a www page from the
app installed last (`frappe/website/page_renderers/template_page.py` walks
installed apps in reverse), and ob_revops is installed after crm, so
`ob_revops/www/crm.html` wins. `crm_ui/build.mjs` makes it on every `bench build
--app ob_revops`: copy CRM's current `frontend/`, apply the anchored `EDITS`
(sidebar item after Dashboard, `/my-day` route, build output), add
`crm_ui/src/revops/`, build to `ob_revops/public/crm`. `www/crm.py` re-exports
CRM's own context. Consequences worth knowing:
- **After every CRM update, rebuild ob_revops** (`bench build` does all apps);
  until then `/crm` serves the previous build of CRM.
- **An edit whose anchor moved stops the build** with the edit's name. Fix the
  edit in `build.mjs`; never copy a whole CRM file into `crm_ui` instead — that
  silently freezes CRM's version of it.
- **`crm.html` is written only after a successful build.** Delete
  `ob_revops/www/crm.html` to fall back to CRM's own page.
- New CRM-side pages go under `crm_ui/src/revops/` and import CRM's own pieces
  (`@/components/LayoutHeader.vue`) for the native look; frappe-ui is CRM's
  pinned version.
- **Press deploys CRM `main`, which can be ahead of this bench.** CRM 1.88 moved
  to frappe-ui 1.0.0-rc.2, which dropped `FeatherIcon` and moved the ListView
  family and charts to `frappe-ui/experimental`; the Press build failed on it.
  Import moved pieces from `@/revops/compat`, icons from `~icons/lucide/*`. Before
  pushing frontend changes, also build against CRM `main`: clone it, `yarn install`
  in its `frontend/`, then `OB_REVOPS_CRM_FRONTEND=<clone>/frontend node
  crm_ui/build.mjs` (rebuild normally afterwards; it writes the same output).

**My Day shares its hours with ob_projects.** CRM blocks are `OB Time Entry`
rows with `reference_doctype`/`reference_name`/`reference_url` (ob_projects' fields)
and the CRM activity type from FCRM Settings (`my_day.block_before_insert`, which
also checks the booker owns the record). Moving, splitting, removing and submitting
call ob_projects' endpoints, so both My Day pages agree and one day is one
timesheet. Both list the same work: CRM's lists every open project task assigned to
you, and ob_projects' shows CRM's leads, deals and tasks through the
`ob_projects_day_sources` hook (`my_day.day_cards`). CRM's My Day refetches on
ob_projects' `ob_task_updated` and `ob_block_updated`. Using it needs an Employee
record and the Projects User role on top of Sales User.

**Projects in CRM are those of teams ticked "Share outside OB Projects"** (OB Team
`share_outside`, ob_projects' field; `tasks/projects.py`). The New task dialog
(Tasks page Create, My Day, a campaign) makes a project task on one of them, or a
CRM Task on a lead or deal, and can create an internal project for a shared team.

**Money is on permlevel 1; permissions live in code.** `foundations/permissions.py`
puts the deal value split, campaign budget/target CPL and ad spend on permlevel 1
(Sales Manager, Marketing Manager, System Manager) and writes Custom DocPerms for
the marketing doctypes on every migrate. CRM's `/crm` honours permlevels: the side
panel hides the field, `frappe.client.get` blanks it, list queries drop the column.
`deal_value` (first-year total) stays on permlevel 0 and still shows the sum. Once
a doctype has Custom DocPerms Frappe ignores its JSON perms — change them in
`permissions.py`.

**Six areas, one app.** Marketing, tasks, marketing cycle, sales cycle,
insights and foundations each live in `ob_revops/<area>/` with their own
`fields/<area>.py`, `hook_parts/<area>.py`, tests `test_<area>_*.py`, CRM pages
`crm_ui/pages/*.json` and Vue under `crm_ui/src/revops/<area>/`. Who owns which
doctype/field is fixed in `docs/CONTRACTS.md`; the feature list and status is
`docs/ROADMAP.md`; platform credentials `docs/API_ACCESS.md`; the atom install
`docs/ROLLOUT.md`. Run bench/node/yarn/git through `tools/locked` when more than
one session works on the bench.

**Settings live on CRM's own `FCRM Settings`, in a "RevOps" tab** — the user
asked for that over a separate settings doctype. They are edited in Desk
(`/app/fcrm-settings`). CRM's `/crm` settings modal is a hardcoded Vue menu with
no extension point, so our panes reach it only through anchored edits in
`crm_ui/build.mjs` (see Native first below); `apps/crm` itself is never edited.

**Native first (decided 2026-10-17).** Before building, use what CRM, ob_projects
and onechat already do; ob_revops adds only the RevOps layer on top:
- Forms are CRM Forms. A Web Form carries `revops_campaign`/`revops_offer`;
  `marketing/web_forms.py` sets channel, campaign, offer, owner (staff at a stall),
  consent and a duplicate flag. onebook.app keeps its own designed forms posting to
  `marketing.capture.submit_lead` (option B), touch data from `ob_capture.js`;
  it answers the same whether or not the person is already a lead. The Next.js
  site proxies to it server-side (visitor IP in `X-Forwarded-For`, which Frappe
  reads first); multi-step forms post later answers to `add_followup` with the
  one-use token `submit_lead` returns. Wizard answers map to CRM fields only on
  exact fits (`defaults.WEBSITE_*_MAP`); the rest stay in the comment.
- Ad-platform feedback (`marketing/conversions.py`): New, MQL, Qualified, Demo and
  Won go to Google, Meta (with fbc/fbp) and LinkedIn for consenting leads only
  (consent on the lead or any of its deals), rechecked at send. Campaigns optimise
  on MQL: Won is too rare to train on. The site's own server-side Lead events are
  to be switched off. Test mode per integration (Meta test event code, Google
  validate-only) marks rows Tested; the platform's reply is kept on the row.
  Meta's CRM integration matches on its own `lead_id`, so only leads from Meta
  lead forms (CRM's Facebook lead sync) feed lead-ad optimisation; others go on
  hashed email/phone. Event times are converted from the site's zone
  (`connectors.epoch_seconds`): Press servers run UTC.
- Nurture and timed follow-ups are CRM Workflow Automations, seeded by
  `foundations/flows.py` when missing and never overwritten: Nurture (switched off,
  they email customers), Speed to lead, Win back lost deals, Overdue Nurture
  revisit (switched on, run as Administrator because web leads are made by Guest).
  Flow conditions see only the record, never the database, so "touched" reads
  `first_responded_on` and `last_attempt_on`. Flows are edited by System Managers
  only, because a flow can run scripts and call webhooks. Tests trial-run them
  (`frappe.automation_engine.api.trial_run`).
  Kept in code on purpose: the MQL hand-off SLA (it owns Met/Breached state the
  queue and Insights read), renewal tasks (a date trigger misses renewals entered
  inside the notice window), re-engaging untouched leads (activity across four
  tables) and campaign pacing alerts (computed metrics). onechat used to ship its own
  `Automation Flow` doctype, which replaced Frappe's on sync and broke the engine;
  onechat's is now `OneChat Flow` (patch `onechat.patches.rename_flow_doctype`).
  Seeding skips while `Automation Flow` is not Frappe's (module Automation).
- WhatsApp is onechat. `marketing/onechat_bridge.py` copies a chat link's campaign
  and offer onto the lead, raises CRM's "prospect replied" event for WhatsApp, and
  on a win links the deal's chats to our customer so onechat's own win hand-off
  doesn't make a second, Individual customer. The win hand-off is ob_revops'.
- Demo booking (decided 2026-11-25, replaces Calendly): **Meeting Type** (settings
  pane in CRM Settings → RevOps; host mode One person / Group / Round robin, hosts,
  also-invite, notice, cap, location, page text) and **Booking** own the scheduling.
  A booking makes the lead through `create_inbound_lead`, a Demo CRM Task, a My Day
  block per attendee (owned by them, moved only through the booking:
  `bookings.guard_block`) and the calendar Event with a Meet link. Availability is
  live: host hours (Team Setup, `Host Availability`) minus holidays, HRMS leave,
  submitted days, My Day and Google-synced events. The lead's owner presents when
  they host the type and are free; round robin is fewest meetings in 30 days.
  Public pages `/book/<slug>` and `/book/manage` (design C, compact in an iframe)
  are shown at `onebook.app/book` through the website's rewrite
  (`docs/BOOKING_WEBSITE.md`); the Demos sidebar page lists every booking.
  Design: `docs/superpowers/specs/2026-11-25-demo-booking-design.md`.
- Partners (decided 2026-10-18): recruited as CRM Leads of type Partner
  (`custom_lead_type`, atom's own field; made by ob_revops only where missing),
  never converted to deals. A signed partner is ERPNext's **Sales Partner** with
  kind, category (Enabler / Referral / Sales / Implementation), profession, status,
  payout terms and agreement fields; "Make partner" on the Partners page creates it
  and links it to the lead. Client leads and deals credit partners through
  `referral_partner`; a win's commission follows the partner's payout basis
  (`sales.handoff.commission`). Page: `sales/partners.py`, `crm_ui/src/revops/sales/Partners.vue`.
- Internal work and its board, team schedule: ob_projects. Lead routing: CRM
  Assignment Rules.
- CRM's Settings modal has a RevOps group (Ad & Organic Data, Team Setup), added by
  `build.mjs` from `crm_ui/pages/*.json` with `"settings": true`.

**`apply_model` runs once per site, from two places.** The patch covers sites
that already had the app; `after_install` covers fresh installs, because Frappe
marks every patch done on install. **Installing this app on atom therefore runs
the status and source mapping on live data** — get the user's go-ahead first.
`after_migrate` only creates what is missing and never overwrites, so edits made
in the UI survive.

**A single doctype ignores custom-field defaults once it has stored values.**
That is why `seed_settings` writes the RevOps switches explicitly; without it
every rule started switched off (found by the tests).

**CRM's UI draws forms from `CRM Fields Layout` records**, not the doctype. A new
field is invisible in `/crm` until `setup.ensure_layouts` adds it to the Side
Panel or Quick Entry layout. Tabbed layouts are left alone rather than guessed at.

**Rules never refuse a lead that arrived on its own.** `rules.is_interactive()`
— a signed-in person in a request, not an import — decides whether a missing
source is an error or gets filed as `Unattributed`. Facebook sync, web forms and
background jobs always get through. The source and offer checks fire only on
insert or when the source changes, so history without an offer stays editable.
A converted deal skips the source check: the lead was the gate.

**Names CRM depends on.** CRM defaults new leads to `New`, marks converted ones
`Qualified` with `db_set` (skipping validation — so the ICP-fit-to-qualify rule
only catches hand edits), and its Facebook sync writes source `Facebook`. All
three records stay. `Facebook` stays the source (the sync can't tell paid from
organic); the Facebook Lead Form's campaign and offer fill the lead. Deal lost reasons reuse CRM's own names (Pricing, Competition, Budget
Constraints, …) rather than duplicating them.

## Where it sits

| What | Where |
|---|---|
| Bench | `/workspace/development/project-bench` (port 8002) |
| Dev site | `project.localhost` |
| Test site | `project-test.localhost` — **tests run here only**; they create and delete documents |
| Live | `https://atom.onebook.app` — CRM at `/crm`. Real customer data. Read-only unless the user says otherwise |
| Depends on | `crm` (Frappe CRM 1.86) and `ob_projects` (and through it ERPNext) — both in `required_apps` since My Day |

**Never edit `apps/crm`.** Everything this app needs on CRM's doctypes goes in as
custom fields, property setters, records (statuses, sources) or `doc_events`
hooks owned here; CRM's frontend changes go through the anchored edits in
`crm_ui/build.mjs` (see the override below). CRM is upstream and gets pulled on
every `bench update`.

**Two apps, one direction.** ob_projects must not learn about CRM; this app
depends on ob_projects, never the reverse. My Day reuses ob_projects' blocks,
block endpoints and timesheet submission. **Installing ob_revops on a site
therefore installs ob_projects and ERPNext there too** — on atom that is part of
the go-ahead, alongside the status/source mapping.

## The model we agreed (2026-10-08)

### Lead: three questions, three fields

The live statuses mixed stage, ICP fit and next action in one field. They are
split:

- **Stage** — `CRM Lead.status`: New → Attempting Contact → Connected → Nurture →
  Qualified, plus Disqualified (type Lost). Nurture needs a revisit date.
  Disqualified needs a reason: Not ICP, Different Need, Junk / Invalid Contact,
  Duplicate, Unresponsive, Student / Job Seeker / Vendor Pitch.
- **ICP fit** — new field `icp_fit`: A – Ideal, B – Good, C – Weak, X – Not ICP.
  **The criteria are settings, not code** (industry, staff band, turnover band,
  current system, geography) — the user wants to tune them. Default draft:
  A = manufacturing / distribution / trading, 11–200 staff, on Tally/Excel/legacy,
  India or an ABM country; B = adjacent industry or small with real complexity;
  C = 1–10 staff, simple need; X = individual, student, or a need we don't serve.
- **Intent** — CRM's own `lead_temperature` (Cold / Warm / Hot), which existed but
  was empty on every live lead. Hot = asked for demo, pricing, trial or audit, or
  replied positively. Warm = engaged (download, webinar, Self Diagnose, a reply).
  Cold = nothing yet.

**MQL** is computed, not chosen: fit A/B and intent Warm/Hot and not Disqualified,
with `mql_on` stamped the first time it becomes true. **SQL** is conversion to a
deal. `custom_lead_type` (Client / Partner) already exists on atom; partner leads
stay out of client funnel and CAC numbers.

Live status → new model (confirmed with the user):

| Live status | Becomes |
|---|---|
| New | New |
| Open – Do call | Attempting Contact |
| Contacted | Connected |
| High Indent – Nurture | Nurture + Hot |
| Maybe – ICP Less Indent ("maybe ICP, low intent") | Nurture + fit C + Cold |
| Rethink – Different Need | Disqualified (Different Need) |
| Junk – Don't Touch | Disqualified (Junk / Invalid Contact) |

### Deal

Stages: Meeting to Book (10) → Discovery Done (20) → Demo / Process Audit (30) →
Proposal Sent (50) → Negotiation (70) → Ready to Close (90) → Won; Stalled (On
Hold, needs a follow-up date, replaces Got Ghosted); Lost (needs a reason and,
where there is one, the competitor). "Rethink – Diff Need" and "Junk – Use Less"
become Lost with a reason, so they stop inflating pipeline.

Value is split, because `deal_value` was 0 on 14 of 16 live deals and CAC payback
needs recurring revenue on its own: `implementation_fee`, `hosting_mrr`,
`support_amc`, and first-year value = fee + 12 × MRR + AMC written into
`deal_value`.

### Source: four layers, never one dropdown

| Layer | Field | Answers |
|---|---|---|
| Channel | `source` (CRM Lead Source) + `channel_group`, `is_paid` on the source | Where did they come from |
| Campaign | `campaign` → Marketing Campaign | Which campaign or list |
| Offer | `offer` → Lead Offer | Which CTA they took |
| Touch | `utm_*`, `gclid`, `fbclid`, `li_fat_id`, landing page, referrer — first touch **and** last touch | Captured by web forms, not typed |

Channel groups: Outbound (Cold Call, Cold Email (Apollo), LinkedIn Outreach, ABM,
List Import), Inbound – Organic (Website – Search / Direct / Unattributed, YouTube,
Instagram, LinkedIn Organic, WhatsApp), Inbound – Paid (Google Ads, Meta Ads,
LinkedIn Ads, YouTube Ads), Referral (Customer Referral, Personal Network,
Customer's Vendor), Partner (Sales Partner, CA / Accountant Partner, Frappe
Ecosystem), Events (Webinar, Exhibition / Event, Walk In), Existing (Existing
Customer — upsell deals only).

Offers: Demo Request, Free Trial, Process Audit, Self Diagnose, Migration
Assessment, Pricing / Quote, Content Download, Webinar Registration, WhatsApp
Chat, Contact Form. On atom, "Free Trial", "Process Audit", "Self Diagnose",
"Migration" and "Demo" were sources; they are offers.

Live source → new layers: Campaign (26) → **Google Ads** (confirmed); ABM (23) →
ABM + campaign "ABM – Denmark 2026" (all 23 are Denmark); the three bulk imports
(2026-06-18: 48, 2026-06-25: 38, 2026-08-01: 63 by Administrator) → List Import
with one campaign per batch; Known → Personal Network; Reference → Customer
Referral; YT Video → YouTube. A lead whose origin is unknown is **Unattributed** —
never guess a channel to make a report look complete.

### Rules that keep the numbers honest

- Source is required on every new lead; offer is required when the channel is
  Inbound; ICP fit is required before Qualified.
- Imports carry a campaign and run a dedupe on normalised mobile (last 10 digits)
  and lower-cased email. atom had 6 duplicate mobiles and 2 duplicate emails.
- Lead → deal conversion copies channel, campaign, offer and touch fields. Check
  what `crm_lead.py`'s conversion copies before relying on matching fieldnames.
- Report cohorts by **lead-created month**, not close month. Show first-touch and
  last-touch side by side, plus self-reported source. No multi-touch model until
  volume justifies one.
- Normalise money to INR; LinkedIn and Meta ad accounts are often billed in USD.

## What atom looked like (read 2026-10-08)

399 leads, 16 deals (5 Won ≈ ₹18L, open ≈ ₹16L), 68 CRM Tasks (all on leads, 10
overdue), 14 manual call logs, no Facebook lead sync, no telephony. 276 leads had
no source. `lead_score` and `lead_temperature` empty everywhere; `industry` blank
on 377; `no_of_employees` = 1-10 on 381 (the form default, not data);
`first_responded_on` on 3, so speed-to-lead is not measurable yet. Existing custom
fields: `CRM Lead.custom_lead_type`, `CRM Lead.custom_meeting_date`,
`CRM Deal.erpnext_customer`. A personal Gmail user owned 24 leads — raised with the
user as an access question.

## Planned shape

Built in this order; each step should leave the numbers more trustworthy than
before it.

1. Capture: **done on dev** — fields, records, rules, mapping, settings tab.
   Still open: web form UTM capture on onebook.app, import dedupe, tagging atom's
   blank-source bulk imports (Jun 18, Jun 25, Aug 1) as List Import with a
   campaign each, and the ABM – Denmark 2026 campaign.
2. Marketing work in ob_projects: internal projects, task types, campaign link,
   My Day showing CRM Tasks alongside.
3. Spend: `Ad Spend Daily` from CSV first, then Google Ads, Meta Insights,
   LinkedIn adAnalytics. Apollo enrichment for the empty firmographics.
4. Metrics and dashboards (Frappe Insights over the same database).
5. Feedback loops: Google offline conversions / Enhanced Conversions for Leads,
   Meta Conversions API for CRM, LinkedIn Conversions API.
6. Organic: GA4, Search Console, YouTube Analytics, Instagram, LinkedIn page.

Platform API access (Google Ads developer token, LinkedIn Advertising and
Community Management APIs, Meta app review) takes weeks — request it before the
code needs it. Uploading hashed lead data to ad platforms and enriching through
Apollo falls under India's DPDP Act: consent wording on forms comes first.

## Working habits

- **Data changes on atom need the user's explicit go-ahead,** every time. Status
  and source migrations run on `project.localhost` first, as patches, and are
  reviewed before they reach atom.
- **No real PII leaves atom.** Dev data is synthetic, shaped like atom's
  distribution (sources, statuses, months, deal sizes), never copied rows.
  `ob_revops/demo.py` seeds it (`bench --site project.localhost execute
  ob_revops.demo.seed`, undo with `.clear`): ~105 leads Jun–Oct 2026 across
  every channel, 9 campaigns, deals with value splits, tasks, notes and
  backdated status history. It refuses to run outside dev sites. If `bench
  execute` reports `name 'ob_revops' is not defined`, the function raised —
  run it from a Python shell to see the real error.
- Credentials (ad platform tokens, Apollo key) live in Password fields or
  `site_config.json`, never in the repo.
- Tests: `bench --site project-test.localhost run-tests --app ob_revops`.
- `bench --site project.localhost migrate` after touching fields, doctypes or
  fixtures.
- Comments explain *why*; name tests after the behaviour.
- When CRM or Frappe behaves unexpectedly, read its source in `apps/crm` or
  `apps/frappe` before working around it.
