# GitHub Actions

| Workflow | Runs on | Does |
|---|---|---|
| `ci.yml` — Lint | pull requests | ruff (0.14.10, as in pre-commit) on the Python files the PR changes |
| `ci.yml` — Build and server tests | pull requests, pushes to `dev` / `main` | bench with Frappe and ERPNext `version-16`, CRM `main`, ob_projects `main`; builds CRM and the `/crm` override; runs `bench run-tests --app ob_revops` |
| `claude-review.yml` | pull requests (not drafts, not forks) | Claude reviews the diff against CLAUDE.md and leaves inline comments plus a summary |
| `claude.yml` | `@claude` in a PR comment or review | Claude answers the question on the PR; it cannot push |

## One-time setup (repo admin)

1. **Install the Claude GitHub App** on `OneBook-ERP/ob_revops`:
   https://github.com/apps/claude. The easiest route is running
   `/install-github-app` in Claude Code from this repo, which also stores the
   secret below.
2. **Claude credentials**, one of these as a repo secret
   (Settings → Secrets and variables → Actions):
   - `ANTHROPIC_API_KEY`: an API key from console.anthropic.com, billed per use; or
   - `CLAUDE_CODE_OAUTH_TOKEN`: from `claude setup-token`, uses a Claude subscription.
3. **`OB_PROJECTS_TOKEN`**: ob_projects is private, so CI clones it with a token.
   Create a fine-grained personal access token with access to
   `OneBook-ERP/ob_projects` only, permission *Contents: Read-only*, and save it
   as this repo's secret `OB_PROJECTS_TOKEN`.
4. Optional, once CI has passed a few times: Settings → Branches → protect `dev`
   and `main`, requiring "Build and server tests" (and "Lint (changed files)").

## Notes

- Lint only checks changed files because the repo predates the linter (38 ruff
  findings and 108 unformatted files on 2026-11-25). Clean those up in one
  commit before making lint repo-wide.
- The full suite is ~410 tests and takes about 4 minutes once the bench is
  installed; the whole job is mostly bench setup and the CRM build.
- If CRM `main` moves code one of `crm_ui/build.mjs`'s anchored edits expects,
  the build step fails naming that edit. Fix the edit, not by copying CRM files.
