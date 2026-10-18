# Contracts between areas

Six areas are built in parallel (see `docs/ROADMAP.md`). Anything one area makes
and another uses is fixed here; build it exactly as written. Change a contract
only by editing this file in the same commit and saying so in your report.

## Where each area puts its code

| Area | Python package | Fields | Hooks | Tests | Frontend |
|---|---|---|---|---|---|
| marketing | `ob_revops/marketing/` | `ob_revops/fields/marketing.py` | `ob_revops/hook_parts/marketing.py` | `ob_revops/tests/test_marketing_*.py` | `crm_ui/src/revops/marketing/` |
| tasks | `ob_revops/tasks/` | `ob_revops/fields/tasks.py` | `ob_revops/hook_parts/tasks.py` | `ob_revops/tests/test_tasks_*.py` | `crm_ui/src/revops/tasks/` |
| cycle (marketing cycle) | `ob_revops/cycle/` | `ob_revops/fields/cycle.py` | `ob_revops/hook_parts/cycle.py` | `ob_revops/tests/test_cycle_*.py` | `crm_ui/src/revops/cycle/` |
| sales (sales cycle) | `ob_revops/sales/` | `ob_revops/fields/sales.py` | `ob_revops/hook_parts/sales.py` | `ob_revops/tests/test_sales_*.py` | `crm_ui/src/revops/sales/` |
| insights (dashboards) | `ob_revops/insights/` | `ob_revops/fields/insights.py` | `ob_revops/hook_parts/insights.py` | `ob_revops/tests/test_insights_*.py` | `crm_ui/src/revops/insights/` |
| foundations | `ob_revops/foundations/` | `ob_revops/fields/foundations.py` | `ob_revops/hook_parts/foundations.py` | `ob_revops/tests/test_foundations_*.py` | `crm_ui/src/revops/foundations/` |

- **Fields** module: `def get_custom_fields() -> {doctype: [field dicts with insert_after]}`; merged automatically.
- **Hooks** module: plain dicts named `doc_events` and/or `scheduler_events`; merged automatically. Never edit `hooks.py` itself except to add a hook kind the registry lacks (say so in your report).
- **Pages in CRM's sidebar**: one file `crm_ui/pages/<id>.json` — `{"label","icon" (lucide name),"route" (route name),"path","component" (relative to crm_ui/src/revops),"order"}`, plus `"sidebar": false` for a page reached through another page's tabs (`components/tabs.js`) and `"settings": true` + `"roles"` for a pane in CRM's Settings modal (RevOps group). Orders: My Day 10, marketing 20–29, tasks 30–39, cycle 40–49, sales 50–59, insights 60–69, foundations 70–79.
- **Use CRM and ob_projects before building**: forms are CRM Forms (`marketing/web_forms.py` hooks them), nurture and timed follow-ups are CRM Workflow Automations (`foundations/flows.py` seeds them), lead routing is CRM Assignment Rules, internal work and its board are ob_projects, WhatsApp is onechat (`marketing/onechat_bridge.py`). Build a page only for what none of them does.
- **Doctypes**: module `OB RevOps`, JSON + `.py` + `__init__.py` under `ob_revops/ob_revops/doctype/<snake_name>/`.
- **Patches**: append one line to `ob_revops/patches.txt` under `tools/locked`.
- **Shared frontend helpers** in `crm_ui/src/revops/` (`api.js`, `useQuery.js`, `design/`, `useBlockResize.js`, `components/PageHeader.vue`, `components/PageTabs.vue`, `components/SettingsPane.vue`) are read-only for areas; add your own files instead. CRM's own components (`@/components/LayoutHeader.vue`, etc.) may be imported.
- Shared core files (`custom_fields.py`, `setup.py`, `rules.py`, `defaults.py`, `api/my_day.py`, `crm_ui/build.mjs`) belong to no area: don't edit them; if you must, keep it to the smallest change and list it in your report.

## Doctypes other areas read

**Ad Spend Daily** (marketing makes, insights reads) — one row per day per ad (or campaign when ad-level is unknown):
`date` Date · `platform` Select (Google Ads, Meta Ads, LinkedIn Ads, YouTube Ads, Other) · `account_id` Data · `campaign` Link UTM Campaign · `platform_campaign_id` Data · `platform_campaign_name` Data · `ad_group` Data · `ad` Data · `impressions` Int · `clicks` Int · `spend` Currency · `currency` Link Currency · `spend_inr` Currency · `platform_leads` Int. Unique on (date, platform, platform_campaign_id, ad_group, ad).

**Organic Metric Daily** (marketing makes, insights reads):
`date` Date · `platform` Select (GA4, Search Console, YouTube, Instagram, LinkedIn Page) · `entity_type` Data · `entity` Data · `metric` Data · `value` Float.

**RevOps Integration** (marketing makes; foundations sets permissions):
`platform` Select (Google Ads, Meta Ads, LinkedIn Ads, Apollo, GA4, Search Console, YouTube, Instagram, LinkedIn Page) · `enabled` Check · `account_id` Data · `api_key`, `client_id`, `client_secret`, `refresh_token`, `access_token` Password · `last_synced_at` Datetime.

**RevOps Sync Log** (marketing makes): `integration` Link RevOps Integration · `started_at`, `finished_at` Datetime · `status` Select (Running, Success, Failed) · `rows` Int · `error` Small Text.

## Fields other areas read

| Doctype | Field | Type | Owner |
|---|---|---|---|
| UTM Campaign | `campaign_status` | Select Planned/Live/Paused/Done | marketing |
| UTM Campaign | `campaign_owner` | Link User | marketing |
| UTM Campaign | `offer` | Link Lead Offer | marketing |
| UTM Campaign | `landing_page` | Data | marketing |
| UTM Campaign | `target_leads`, `target_mqls` | Int | cycle |
| UTM Campaign | `target_cpl` | Currency | cycle |
| UTM Campaign | `brief`, `audience` | Text Editor, Small Text | cycle |
| CRM Task | `task_type` | Select Call/Email/WhatsApp/Meeting/Demo/Proposal/Follow-up/Other | tasks |
| CRM Task | `outcome` | Select Connected/No Answer/Call Back/Not Interested/Done | tasks |
| CRM Lead | `contact_attempts` | Int | sales |
| CRM Deal | `won_project` | Link Project | sales |

Already built (core): lead/deal `icp_fit`, `offer`, `campaign`, `mql`, `mql_on`, `revisit_on`, `utm_*`, click IDs, first touch; deal `implementation_fee`, `hosting_mrr`, `support_amc`, `follow_up_on`, `competitor`; `CRM Lead Source.channel_group`/`is_paid`; `UTM Campaign.channel`/`start_date`/`end_date`/`budget`. (`OB Time Entry.reference_doctype`/`reference_name`/`reference_url` are ob_projects' own since 2026-10-18.)

## Roles (foundations makes, everyone uses)

`Marketing User`, `Marketing Manager` alongside CRM's `Sales User`, `Sales Manager`. Marketing doctypes: Marketing Manager full, Marketing User read/write, Sales roles read. Money (spend, budgets, CAC) visible to managers and System Manager only.

As built (`ob_revops/foundations/permissions.py`, re-applied on every migrate, skipped until a doctype or field exists):
- Lead Offer, UTM Campaign, Ad Spend Daily, Organic Metric Daily: Marketing Manager full; Marketing User read/write/create (no delete); Sales User and Sales Manager read.
- RevOps Integration (holds credentials): Marketing Manager full; Marketing User read only; Sales roles none. RevOps Sync Log: Marketing roles and Sales Manager read; Marketing Manager may delete.
- Permlevel 1 (money): `CRM Deal.implementation_fee/hosting_mrr/support_amc`, `UTM Campaign.budget/target_cpl`, `Ad Spend Daily.spend/spend_inr`. Read: Sales Manager, Marketing Manager, System Manager. Write: System Manager plus Sales Manager on deals, Marketing Manager on campaigns and spend. A new money field joins by adding it to `MONEY_FIELDS` there.
- Rules are Custom DocPerms: once one exists Frappe ignores the doctype JSON's own perms, so **a permission change for these doctypes goes in `permissions.py`, not the doctype JSON**.
- Server code that reads money for people without the role (dashboards) must use `frappe.get_all`/`frappe.db` deliberately or check `has_permlevel_access`; `frappe.get_list` drops permlevel-1 columns silently for them.
