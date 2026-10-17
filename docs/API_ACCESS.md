# API access checklist

Platform access takes weeks to approve, so apply before the sync code needs it.
Everything is entered in **CRM → Settings → RevOps → Ad & Organic Data →
Integrations** (Marketing Manager or System Manager). Secrets never go in the
repo or in chat.

Lead times are typical, not promised; they change often. Check each platform's
current docs when you apply.

## How each platform connects

| Platform | How | Why |
|---|---|---|
| Google Ads, GA4, Search Console, YouTube | **Connect Google** (one sign-in for all four) | OAuth; the refresh token stays on the server |
| Google Ads developer token | **Paste** on the Google Ads row | Issued by the Google Ads API Center, not by any sign-in |
| LinkedIn Ads | **Connect LinkedIn Ads** | LinkedIn only allows member sign-in for its marketing APIs |
| LinkedIn Page | **Connect LinkedIn Page** (its own LinkedIn app) | Community Management API sits on a separate app |
| Meta Ads, Instagram | **Paste a System User token** | Never expires and belongs to the Business Manager, not a person; a Facebook Login token dies after 60 days |
| Apollo | **Paste the API key** | Apollo only offers keys |

The Connect buttons run on Frappe's own OAuth client (Connected App + Token
Cache, `marketing/oauth.py`). Syncs use the token of the person shown as
"Connected by"; whoever connects should use a OneBook company login, so access
survives people leaving.

## Setting up a Connect button (once per provider)

1. In the pane, enter the provider's **OAuth client ID and secret** and press
   *Save client*. The card then shows the **Redirect URI** for this site.
2. Register that Redirect URI with the provider (below).
3. Press **Connect**, sign in with the company account, allow access. You come
   back to the pane and the card shows *Connected*.

**Google** (Google Cloud console → APIs & Services):
- Enable *Google Ads API*, *Google Analytics Data API*, *Search Console API*,
  *YouTube Data API v3* and *YouTube Analytics API*.
- OAuth consent screen: user type **Internal** if OneBook is on Google Workspace
  (no Google verification needed). If **External**, publish it to **Production**
  — in Testing, refresh tokens die after 7 days — and expect Google's
  verification for the Google Ads scope (several days).
- Credentials → OAuth client ID → *Web application*; add the Redirect URI.
- The pane asks Google for offline access, so a refresh token comes back.

**LinkedIn** (linkedin.com/developers → your app → Auth):
- Add the Redirect URI under *Authorized redirect URLs*.
- LinkedIn Ads app: products *Advertising API* (scopes `r_ads`,
  `r_ads_reporting`, `rw_conversions`, `r_marketing_leadgen_automation`).
- LinkedIn Page app: product *Community Management API* (scopes
  `r_organization_social`, `r_organization_admin`).
- Refresh tokens last a year; the card shows *Reconnect before …* and turns red
  a month ahead.

Scopes and endpoints are seeded on the Connected App records (Desk:
`/app/connected-app`); edit there only if a provider changes them.

## What to apply for

| Platform | Apply for | Where | Typical lead time |
|---|---|---|---|
| Google Ads | **Developer token** (Basic access) on a Google Ads **manager (MCC) account**; then *Connect Google* | Google Ads → manager account → Admin → API Center | Test access immediately; Basic access review 1–3 weeks (they ask for a design doc of the tool) |
| Meta Ads | A Meta **business app** with *Marketing API*; **Business Verification**; **App Review** for `ads_read` (`leads_retrieval` + `pages_read_engagement` for lead forms, `ads_management` for Conversions API); then a **System User** with the ad account assigned and a never-expiring token | developers.facebook.com → My Apps; Business Settings → Users → System users | Verification 2–10 working days (GST / incorporation papers matching the business name); App Review 1–3 weeks per round |
| LinkedIn Ads | **Advertising API** product on a LinkedIn developer app | linkedin.com/developers → app → Products | 1–4 weeks; the app must be verified by a LinkedIn Page admin first |
| LinkedIn Page | **Community Management API** on a **separate app** | Same portal → Products | 2–6 weeks; asks for a screencast |
| GA4 / Search Console / YouTube | Nothing to apply for beyond the Google consent screen; the connecting user needs Viewer on the GA4 property, full user on Search Console, and to own the channel | — | Same day (YouTube quota increase: 2–6 weeks if ever needed) |
| Instagram | Professional account linked to the Facebook Page; `instagram_basic`, `instagram_manage_insights` through Meta's App Review | Same Meta app | Rides on Meta's review |
| Apollo | **API key** on a paid plan with API access | Apollo → Settings → Integrations → API | Same day. **DPDP Act:** enrich Indian leads only after the consent wording is live on forms |

## Order to apply in

1. **Meta Business Verification** — the slowest; it blocks Meta Ads, lead forms
   and Instagram. Have incorporation papers and the GST certificate ready.
2. **Google Ads developer token** — needs the manager account first.
3. **LinkedIn Advertising API**, then **Community Management API** on its own app.
4. **Google consent screen** to Internal / Production, then *Connect Google*.
5. **Apollo key** last, after the DPDP consent text is live on the forms.

## Who holds what

- Apply under a OneBook company account, not a personal one.
- The person who connects or pastes needs Marketing Manager in ob_revops.
- Record who applied and when in the RevOps Integration record's comments.
