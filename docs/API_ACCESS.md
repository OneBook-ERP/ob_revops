# API access checklist

Platform access takes weeks to approve, so apply before the sync code needs it.
Each grant ends up in one **RevOps Integration** record per platform (Desk:
`/app/revops-integration`, Marketing Manager or System Manager). Secrets go in its
Password fields only — never in the repo, never in chat.

Lead times are typical, not promised; they change often. Check each platform's
current docs when you apply.

| Platform | Apply for | Where | Typical lead time | Fills on RevOps Integration |
|---|---|---|---|---|
| Google Ads | **Developer token** (Basic access) on a Google Ads **manager (MCC) account**; an OAuth client in Google Cloud with the Google Ads API enabled | Google Ads → manager account → Admin → API Center; Google Cloud console → APIs & Services | Test access immediately; Basic access review 1–3 weeks (they ask for a design doc of the tool) | `developer_token`, `client_id`, `client_secret`, `refresh_token`, `login_customer_id` (the MCC ID, digits only), `account_id` (the ad account), `conversion_actions` (for offline conversions later) |
| Meta Ads (Facebook / Instagram) | A Meta **business app** with *Marketing API*; **Business Verification** of OneBook's Business Manager; **App Review** for `ads_read` (and `leads_retrieval` + `pages_read_engagement` for lead forms, `ads_management` for Conversions API) | developers.facebook.com → My Apps; Business Settings → Security Centre (verification) | Verification 2–10 working days (needs GST / incorporation papers matching the business name); App Review 1–3 weeks per submission, often more than one round | `client_id` (app ID), `client_secret` (app secret), `access_token` (long-lived system-user token), `account_id` (`act_…`), `webhook_key` (lead-form webhook verify token) |
| LinkedIn Ads | **Advertising API** product on a LinkedIn developer app (ad reporting via `adAnalytics`, Conversions API) | linkedin.com/developers → app → Products → Advertising API (form) | 1–4 weeks; app must be verified by a LinkedIn Page admin first | `client_id`, `client_secret`, `refresh_token`, `access_token`, `account_id` (sponsored account ID) |
| LinkedIn Page | **Community Management API** (organic page posts and follower stats) — a separate product, usually requested on a **separate app** because LinkedIn does not allow it alongside some other products | Same developer portal → Products → Community Management API | 2–6 weeks; asks for a screencast of the use | `client_id`, `client_secret`, `refresh_token`, `account_id` (organization URN / ID) |
| Apollo | **API key** — needs a paid plan with API access; use a master key only if contact writes are needed | Apollo → Settings → Integrations → API | Same day | `api_key`. **DPDP Act:** enrichment of Indian leads needs the consent wording on forms first |
| GA4 | OAuth client (Google Cloud, *Google Analytics Data API* enabled) and a user with Viewer on the GA4 property; consent screen in **Production** so refresh tokens do not expire after 7 days | Google Cloud console; GA4 Admin → Property access | Same day if scopes are non-sensitive; verification of the consent screen 3–5 days if Google asks | `client_id`, `client_secret`, `refresh_token`, `property_id` (numeric GA4 property ID) |
| Search Console | Same OAuth client with *Search Console API* enabled; the signing-in user must be a verified owner or full user of the property | Google Cloud console; Search Console → Settings → Users | Same day | `client_id`, `client_secret`, `refresh_token`, `property_id` (`sc-domain:onebook.app` or the URL prefix) |
| YouTube | Same OAuth client with *YouTube Data API v3* and *YouTube Analytics API*; channel owner signs in. Data API quota is 10,000 units a day; a quota increase needs an audit | Google Cloud console | Same day; quota audit 2–6 weeks if ever needed | `client_id`, `client_secret`, `refresh_token`, `account_id` (channel ID) |
| Instagram | Instagram **professional (business) account** linked to the Facebook Page; Meta app permissions `instagram_basic`, `instagram_manage_insights` through App Review | Same Meta app and verification as Meta Ads | Rides on Meta's review: 1–3 weeks | `access_token` (system-user token), `account_id` (Instagram business account ID) |

## Order to apply in

1. **Meta Business Verification** — the slowest and it blocks Meta Ads, lead forms
   and Instagram. Have incorporation papers and the GST certificate ready.
2. **Google Ads developer token** — needs the manager account first.
3. **LinkedIn Advertising API**, then **Community Management API** on its own app.
4. One **Google Cloud OAuth client** for GA4, Search Console and YouTube; publish
   the consent screen to Production.
5. **Apollo key** last, after the DPDP consent text is live on the forms.

## Who holds what

- Apply under a OneBook company account, not a personal one, so access survives
  people leaving.
- The person who connects each platform needs Marketing Manager in ob_revops.
- Record who applied and when in the RevOps Integration record's comments.
