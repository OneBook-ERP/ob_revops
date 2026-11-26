# OneBook RevOps — feature list

Everything below lives **inside Frappe CRM** (`/crm`): new pages appear in CRM's
sidebar through ob_revops' override of the CRM page, data sits in CRM's own
records plus ob_revops' additions, and nobody has to leave CRM to do their work.

Status: ✅ built on dev · 🔜 next · 📋 planned · 💭 to decide

Context: OneBook sells managed ERPNext implementation (one-time fee) and hosting
(monthly), mostly to Indian SMB manufacturers, distributors and traders, plus an
ABM push into Denmark. Long, human-led cycle; leads come from list imports, cold
calls, Google Ads, website offers, YouTube, referrals and partners.

---

## 1. Marketing

### 1.1 Campaigns
- 🔜 **Campaigns page** in the CRM sidebar: list and board by status (Planned → Live → Paused → Done)
- ✅ Campaign record (UTM Campaign) with channel, start/end date, budget
- 📋 Campaign goal and targets: leads, MQLs, CPL target, budget pacing
- 📋 Campaign owner, offer and landing page on the campaign
- 📋 Campaign detail view: its leads, deals, spend, tasks and results on one page
- 📋 Campaign brief template (audience, message, offer, channels, timeline)

### 1.2 Channels, sources and offers
- ✅ Four-layer source model: channel (grouped, paid flag) · campaign · offer/CTA · touch data
- ✅ 28 channels in 8 groups; 11 offers with the intent each signals
- ✅ Old atom sources mapped onto the model (one-time patch)
- ✅ Facebook Lead Ads leads filed as Meta Ads + "Meta Lead Form"
- 📋 Self-reported "how did you hear about us" on every form and call script

### 1.3 Lead capture
- 🔜 Website form capture on onebook.app: UTM, click IDs, landing page, referrer, first + last touch (cookie, 90 days)
- 🔜 Lead capture endpoint for onebook.app forms (source/offer set automatically)
- ✅ WhatsApp is onechat's: its tracked chat links carry campaign and offer onto the lead (`marketing/onechat_bridge.py`)
- 📋 Meta Lead Ads sync (CRM has it built in — configure and map to the model)
- 📋 LinkedIn Lead Gen Forms sync
- 📋 Google Ads lead form assets sync
- ✅ Event capture: one CRM Form per event (Settings > Forms) with its campaign and offer on the form; staff at the stall own the leads, duplicates are flagged

### 1.4 Lists, imports and enrichment
- 🔜 List import with a campaign per batch and duplicate check (mobile last-10 digits, email)
- 🔜 Tag atom's three bulk imports (Jun 18, Jun 25, Aug 1) as List Import with a campaign each
- 📋 Apollo: enrich new leads (industry, headcount, revenue, location) — fills atom's empty firmographics
- 📋 Apollo: push lists to sequences; pull replies back as leads (Cold Email (Apollo))
- 📋 Duplicate finder and merge for existing leads

### 1.5 Spend and performance data
- 🔜 Ad spend daily record: platform, account, campaign, ad set, ad, impressions, clicks, spend, platform leads
- 🔜 Spend CSV import (works before any API access is approved)
- 📋 Google Ads API sync (developer token needed — apply early)
- 📋 Meta Marketing (Insights) API sync
- 📋 LinkedIn Ads (adAnalytics) API sync
- 📋 Currency normalisation to INR
- 📋 Organic: GA4 (sessions, conversions by source/landing page), Search Console (queries, clicks, position), YouTube Analytics, Instagram insights, LinkedIn page stats

### 1.6 Feedback to ad platforms
- ✅ Google offline conversions + Enhanced Conversions for Leads (gclid, hashed email/phone), validate-only test mode
- ✅ Meta Conversions API for CRM (MQL, Qualified, Demo, Won; fbc/fbp; test events)
- 📋 LinkedIn Conversions API
- 📋 Consent capture and privacy notice on forms (India DPDP Act) — required before any of the above

### 1.7 Nurture
- ✅ Nurture stage with a revisit date (auto +30 days)
- ✅ Email templates per offer and stage (CRM's own Email Templates)
- ✅ Nurture sequences as CRM Workflow Automations: email, wait for a reply, WhatsApp follow-up, stop on reply by email or WhatsApp. Seeded switched off (`foundations/flows.py`); enable in Settings > Workflow Automations
- 📋 WhatsApp step through a Meta-approved onechat template (today a task for the owner)
- 📋 Re-engagement: leads untouched for N days back into My Day

### 1.8 Content and organic
- 📋 Content calendar: blog, YouTube, Instagram, LinkedIn posts as tasks with channel and publish date
- 📋 Content → leads: which video/post/page produced leads (via UTM and self-reported source)

---

## 2. Task and project management

### 2.1 My Day
- ✅ **My Day page in CRM's sidebar**, after Dashboard
- ✅ Waiting work: CRM tasks, follow-ups (Nurture revisits, Stalled deals), new leads to contact, deals closing soon, internal tasks, carried over
- ✅ Hourly timeline: book, move, resize, split, unbook; tick CRM tasks done
- ✅ Log time; submit the day as a timesheet (shared with ob_projects My Day)
- 📋 Reminders: morning digest of the day, overdue alert
- 📋 Week view

### 2.2 CRM tasks (on leads and deals)
- ✅ Native CRM tasks on leads/deals (CRM)
- 📋 Task types: call, email, WhatsApp, meeting, demo, proposal, follow-up
- 📋 Task outcome on completion (connected, no answer, call back, not interested) that moves the lead's stage
- 📋 "Next step" prompt: closing a task asks for the next one, so no lead goes dark
- 📋 Call cadence: attempt counter on Attempting Contact; after 5 attempts suggest Disqualified (Unresponsive)

### 2.3 Internal sales and marketing work
- ✅ Internal marketing work lives in ob_projects (its board, review and timesheets); a campaign shows its tasks and adds new ones
- 🔜 Create a task from a campaign (linked both ways)
- 📋 Internal projects per function: Marketing – Content, Paid, Events; Sales Ops / Outbound
- 📋 Task types for marketing work: content, social post, paid campaign, SEO, outbound sequence, event, partner, reporting
- 📋 Recurring tasks: weekly SEO report, monthly ad review, list hygiene (Auto Repeat, with ob_projects' no_copy fix)
- 📋 Launch checklist template per campaign

### 2.4 Team and manager views
- ✅ Team day/week: ob_projects' `/team` (not duplicated in CRM)
- ✅ Assignment rules: CRM's Settings > Assignment Rules (a switched-off default rule is seeded)
- ✅ Speed-to-lead: CRM workflow automation, inbound lead untouched 15 minutes → owner and Sales Managers notified and emailed
- 📋 Manager queue: overdue tasks, stalled deals, leads without next step, by rep

### 2.5 Meetings and calls
- 📋 Google Calendar sync for meetings and demos (two-way)
- ✅ Demo booking replacing Calendly: meeting types, round robin hosts, branded public page and iframe, Meet link, emails and reminders, Demos page (`docs/BOOKING_WEBSITE.md`)
- 📋 Meeting notes template (discovery questions) on the deal
- 📋 Call logging: Exotel/Twilio (CRM supports both) or quick manual call log with outcome

---

## 3. Marketing cycle

| Stage | What happens | In CRM |
|---|---|---|
| Plan | Campaign brief, audience, offer, budget, targets | 🔜 Campaign page · 📋 brief, targets |
| Launch | Launch checklist, landing page, tracking checked | 📋 checklist tasks · 🔜 UTM capture |
| Capture | Leads arrive with channel, campaign, offer, touch | ✅ fields and rules · 🔜 website capture · 📋 syncs |
| Qualify | ICP fit + intent; MQL stamped automatically | ✅ ICP rules (settings) · ✅ intent from offer · ✅ MQL stamp |
| Nurture | Not-now leads revisited on a date | ✅ revisit date · 📋 sequences |
| Hand-off | MQL to sales with an SLA | 📋 assignment rules · 📋 hand-off SLA alert |
| Measure | CPL, cost per MQL, MQL→SQL by campaign | 🔜 spend import · 🔜 marketing dashboard |
| Optimise | Pause/scale, feed results back to platforms | 📋 offline conversions · 📋 budget pacing |

---

## 4. Sales cycle

| Stage | What happens | In CRM |
|---|---|---|
| New → Attempting Contact | First touch inside the SLA, call cadence | ✅ stages · 📋 speed-to-lead SLA · 📋 attempt counter |
| Connected | Real conversation, need confirmed | ✅ stage · 📋 call outcome |
| Qualified → Deal | ICP fit required; converts to a deal (= SQL) | ✅ rule · ✅ attribution copied to the deal |
| Meeting to Book → Discovery Done | Discovery meeting, needs and current system | ✅ stages · 📋 discovery template · 📋 calendar |
| Demo / Process Audit | Demo or on-site process audit | ✅ stage · ✅ demo booking |
| Proposal Sent | Implementation fee + hosting MRR + AMC | ✅ value split · 📋 ERPNext Quotation from the deal |
| Negotiation → Ready to Close | Discount approval, contract | 📋 discount approval · 📋 contract / e-sign |
| Won | Customer, project, hosting start | ✅ CRM → ERPNext Customer (built in, switched off) · 📋 auto-create the implementation project in ob_projects |
| Lost | Reason and competitor recorded | ✅ lost reasons · ✅ competitor field · ✅ win-back task in 90 days (workflow automation) |
| Stalled | Parked with a follow-up date | ✅ auto follow-up date · ✅ shows in My Day |

After the sale:
- 📋 Onboarding hand-off to delivery (ob_projects project from template)
- 📋 Hosting renewals and MRR tracking
- 📋 Upsell/expansion deals (source: Existing Customer) → NRR
- ✅ Partners page: partner leads → Sales Partner (enabler, referral, sales, implementation; individual or organisation), referrals, won value and commission per partner

---

## 5. Dashboards

CRM already has a configurable Dashboard page; these are either charts added there
or a "RevOps" dashboard page in the sidebar. 💭 decide which.

### 5.1 Marketing
- 🔜 Spend, leads, CPL, cost per MQL by channel and campaign
- 📋 CTR, CPC, CPM by platform
- 📋 Organic: sessions, search clicks, YouTube views and leads from each
- 📋 Offer performance: leads and MQL rate per CTA

### 5.2 Funnel
- 🔜 Lead → MQL → SQL → Demo → Proposal → Won, by lead-created month (cohort)
- 📋 Time in each stage (from the status change log)
- 📋 First-touch vs last-touch vs self-reported attribution side by side

### 5.3 Sales
- 📋 Pipeline by stage, weighted forecast (CRM forecasting)
- 📋 Win rate by source, cycle length, pipeline velocity
- 📋 Lost reasons and competitor losses
- 📋 Stalled deals and deals without a next step

### 5.4 Unit economics
- 📋 CAC — paid (ad spend) and blended (plus tools and team time from My Day timesheets)
- 📋 CAC payback months, LTV:CAC
- 📋 New MRR, ARR, implementation revenue

### 5.5 Activity and team
- 📋 Speed-to-lead (first response time)
- 📋 Calls, tasks done, overdue tasks per rep
- 📋 Hours by activity per person (from My Day / timesheets)
- 📋 Rep scorecard

### 5.6 Data quality
- 📋 % unattributed leads, missing ICP fit, duplicates, leads without an owner

---

## 6. Foundations

- ✅ ob_revops app: CRM override build, RevOps settings tab on FCRM Settings
- ✅ Data rules: source/offer required for people, never block automatic leads
- ✅ Synthetic reference data on dev
- 🔜 **atom rollout** — install ob_revops (also installs ob_projects + ERPNext there), runs the status/source mapping on the 399 real leads. Needs your go-ahead. Runbook: `docs/ROLLOUT.md`.
- ✅ Roles: Sales User, Sales Manager, Marketing User, Marketing Manager — who sees spend and money (money on permlevel 1)
- ✅ Team Setup page: Employee record + Projects User role for everyone using My Day (roles one click, Employee in Desk)
- 📋 Integration accounts (credentials stored encrypted), sync logs
- 📋 API access requests started early: Google Ads developer token, LinkedIn Advertising + Community Management, Meta app review — checklist in `docs/API_ACCESS.md`

---

## Suggested order

1. **atom rollout** of what's built (model, rules, My Day) — after your go-ahead
2. **Capture**: website UTM capture, list import with campaign + dedupe, tag atom's old imports
3. **Campaigns page + Marketing Tasks page** in CRM
4. **Spend import (CSV)** + **marketing and funnel dashboards** — first real CPL, cost per MQL
5. **Sales cycle tools**: task types/outcomes, speed-to-lead SLA, assignment rules, quotation from deal, won → project
6. **API syncs** (Google, Meta, LinkedIn), Apollo enrichment
7. **Unit economics dashboard** (CAC, payback) once spend and won MRR are reliable
8. **Feedback loops** to ad platforms, nurture sequences, organic data
