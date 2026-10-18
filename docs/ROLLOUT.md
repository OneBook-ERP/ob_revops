# Rollout to atom

Runbook for installing ob_revops on `https://atom.onebook.app`. **Nothing here has
been run against atom.** Every step that changes atom needs the user's explicit
go-ahead, given for this rollout and at the time it runs.

## What installing does to atom

- **Installs two more apps.** `required_apps = ["crm", "ob_projects"]`, and
  ob_projects requires ERPNext. `bench install-app ob_revops` installs whichever
  is missing, with their own setup (ERPNext's setup wizard data, roles, doctypes).
- **Runs the one-time mapping on live data** (`setup.apply_model`, from
  `after_install` — on a fresh install Frappe marks every patch done, so the patch
  does not run; `after_install` does it instead). On atom's 399 leads and 16 deals:

  | Records | Change |
  |---|---|
  | Lead status `Open – Do call` | → Attempting Contact |
  | `Contacted` | → Connected |
  | `High Indent – Nurture` | → Nurture, intent Hot |
  | `Maybe – ICP Less Indent` | → Nurture, ICP fit C, intent Cold |
  | `Rethink – Different Need` | → Disqualified, reason Different Need |
  | `Junk – Don't Touch` | → Disqualified, reason Junk / Invalid Contact |
  | Deal `Got Ghosted` | → Stalled |
  | `Rethink – Diff Need`, `Junk – Use Less` | → Lost with a reason (no longer in pipeline) |
  | Other deal stages | → Meeting to Book … Proposal Sent (`defaults.DEAL_STATUS_MAP`) |
  | Source `Campaign` (26) | → Google Ads |
  | `Known` / `Reference` / `YT Video` | → Personal Network / Customer Referral / YouTube |
  | `Free Trial`, `Process Audit`, `Self Diagnose`, `Migration`, `Demo` | become **offers**; source → Website – Unattributed |
  | **276 leads with no source** | → `Unattributed` |
  | Old statuses / sources / lost reasons | renamed or merged into the new ones; every Link follows |

  Fields are only filled where empty. `ABM` stays the ABM source; the ABM – Denmark
  2026 campaign and the three bulk imports (Jun 18, Jun 25, Aug 1) are tagged
  separately, not by this mapping. The full tables are in `ob_revops/defaults.py`.
- **Turns the data rules on**: source required on new leads, offer on inbound,
  ICP fit before Qualified, Nurture needs a revisit date (`seed_settings`).
- **Adds fields, layouts and records**: custom fields on CRM Lead / Deal / Lead
  Source / UTM Campaign / FCRM Settings; side-panel sections in CRM's layouts;
  new statuses, sources, offers, lost reasons; Activity Type `Sales`.
- **Permissions** (foundations, every migrate): roles Marketing User and
  Marketing Manager; Custom DocPerms on Lead Offer, UTM Campaign and the marketing
  doctypes; deal `implementation_fee` / `hosting_mrr` / `support_amc`, campaign
  `budget` / `target_cpl` and ad `spend` / `spend_inr` move to permlevel 1 —
  readable only by Sales Manager, Marketing Manager and System Manager. **Sales
  Users stop seeing and editing those deal value fields.** CRM Deal's permissions
  become Custom DocPerms (copied from CRM's, then extended), so later changes to
  CRM's own CRM Deal permissions will not reach atom by themselves.
- **Replaces `/crm`** with the ob_revops build (CRM plus My Day, Team Setup and the
  other RevOps pages).
- Each area's `after_install` / `after_migrate` hooks in `ob_revops/hook_parts/`
  also run — read the list before the install; any that changes data needs the
  same go-ahead.

## Pre-checks

1. **Backup with files** and copy it off the server:
   `bench --site atom.onebook.app backup --with-files`. Note the backup paths.
   Test that it restores on a scratch site before going on.
2. **Versions**: atom's Frappe and CRM match the ones ob_revops was built and
   tested against (Frappe v16, CRM 1.86). Same branch for ob_projects and ERPNext
   as on project-bench.
3. **ERPNext on atom**: confirm the user accepts ERPNext being installed. Decide the
   Company (needed for Employees and Timesheets) before the install.
4. **People**: list everyone who uses CRM. Each needs an **Employee** record
   (linked by `user_id`), the **Sales User** role and the **Projects User** role for
   My Day. Marketing people get Marketing User / Marketing Manager. Decide who is
   Sales Manager — only managers see deal money after the install.
5. **The personal Gmail user** owning 24 leads: settle access before roles change.
6. **Dry run** on a copy: restore the atom backup on a scratch site on
   project-bench, run the install there, and compare lead counts per status and
   source before and after against the tables above.
7. Quiet hour: tell the sales team; nobody edits leads during the install.

## Install order

From the bench that serves atom, with the go-ahead:

```bash
bench get-app ob_projects <repo>     # if not on that bench yet
bench get-app ob_revops <repo>
bench --site atom.onebook.app set-maintenance-mode on
bench --site atom.onebook.app install-app ob_revops   # pulls in erpnext + ob_projects
bench build --app ob_revops          # writes ob_revops/www/crm.html; look for "done:"
bench --site atom.onebook.app migrate
bench --site atom.onebook.app set-maintenance-mode off
bench restart
```

If `bench build --app ob_revops` prints `CRM override NOT built`, `/crm` keeps
serving CRM's own page; fix the named edit in `crm_ui/build.mjs` and rebuild.

Then, in the same window, the one-time data cleanup (part of the same go-ahead):
dry run, read the CSV it names under `private/files/`, then apply.

```bash
bench --site atom.onebook.app execute ob_revops.foundations.cleanup.run
bench --site atom.onebook.app execute ob_revops.foundations.cleanup.run --kwargs "{'apply_on': 'atom.onebook.app'}"
```

It fills empty fields from the site's old comments and copies lead attribution
to deals; it never sets Nurture revisit dates (owners do), merges or deletes.

## Verification

1. Counts: leads per status and per source match the dry run; no lead with an
   empty source; 16 deals, none lost or added.
2. `/crm` loads; the sidebar shows My Day and Team Setup after Dashboard.
3. As a Sales User: a deal's side panel has no Implementation Fee / Hosting MRR /
   Support AMC; lists and kanban load without errors. As a Sales Manager: the
   fields show and save.
4. Team Setup (as a Sales Manager): every salesperson shows an Employee and both
   roles; fix any gaps.
5. As a salesperson: My Day shows today's date in India time, their CRM tasks
   and leads; book one card, see it on the timeline and in
   `ob_projects.api.timesheets.get_day`, then remove it.
6. New lead from `/crm` without a source is refused; a web-form lead without one
   is filed as Unattributed.
7. Error Log is empty for the install window.

## Rollback

- **Only the `/crm` page**: delete `apps/ob_revops/ob_revops/www/crm.html` and
  `bench restart` (or clear the website cache). Frappe falls back to CRM's own
  page. Data and rules stay.
- **Rules only**: switch them off in `/app/fcrm-settings` → RevOps tab.
- **Money visibility**: delete the Property Setters with `property = permlevel`
  on those fields and the Custom DocPerms added for CRM Deal; Role Permissions
  Manager → CRM Deal → *Reset to defaults* restores CRM's own.
- **Everything**: restore the pre-install backup
  (`bench --site atom.onebook.app restore <db> --with-public-files … --with-private-files …`).
  This is the only way to undo the status and source mapping — renames and
  merges are not reversible in place. Anything entered after the install is lost
  with it, so decide within the first hours.
- **Uninstall notes**: `bench --site atom.onebook.app uninstall-app ob_revops`
  drops its doctypes and custom fields (and their data: offers, ICP fit, value
  split, attribution) but **does not** undo the mapping, does not remove the
  renamed statuses and sources, and does not uninstall ob_projects or ERPNext.
  Custom DocPerms and Property Setters it created may need deleting by hand.
  Prefer the backup restore.
