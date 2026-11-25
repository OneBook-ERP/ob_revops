# Booking on onebook.app (replacing Calendly)

The booking pages live in ob_revops on atom (`/book/<slug>`, `/book/manage`).
The website shows them at `onebook.app/book/…` by passing those paths through to
atom, the same way its forms already reach CRM. Design and decisions:
`docs/superpowers/specs/2026-11-25-demo-booking-design.md`.

## 1. Pass /book through to atom (Next.js)

In `next.config.js`:

```js
async rewrites() {
  return [
    { source: '/book/:path*', destination: 'https://atom.onebook.app/book/:path*' },
    // The page's own stylesheet, script and API calls.
    { source: '/assets/ob_revops/booking/:path*', destination: 'https://atom.onebook.app/assets/ob_revops/booking/:path*' },
    { source: '/api/method/ob_revops.sales.booking_page.:method', destination: 'https://atom.onebook.app/api/method/ob_revops.sales.booking_page.:method' },
  ]
}
```

Forward the visitor's IP (`X-Forwarded-For`) as for the forms: the booking
endpoints are rate-limited per IP.

Then in CRM → Settings → FCRM Settings (Desk, `/app/fcrm-settings`), Sales Cycle
tab, set **Public booking address** to `https://onebook.app`. Emails and every
"copy link" button use it.

## 2. Replace the Calendly iframe

CRM → Settings → RevOps → **Meeting Types** → *Embed code* copies the snippet.
Paste it where `calendly.com/sharaj-onebook/30min` was embedded. It:

- loads `https://onebook.app/book/<slug>` in a borderless frame (the page drops its
  brand panel inside a frame and shows only the booking card),
- passes the website page's UTM tags into the frame, so the lead's source is kept,
- resizes the frame to the page (`onebook-booking-height` messages).

The meeting type's *Allowed embedding sites* must list `https://onebook.app`
(seeded) or browsers refuse the frame.

Until the rewrite in step 1 is live, the frame can point at
`https://atom.onebook.app/book/<slug>` directly.

## 3. Links on social media

*Copy link* on a meeting type offers a link per channel (LinkedIn, Instagram,
YouTube, WhatsApp, Email) with `utm_source` / `utm_medium` / `utm_campaign` set, so
each booking's lead arrives with its channel. Replace the shared Calendly links
with these.

## Before switching

- Give the meeting type its hosts (it seeds with none and says it isn't taking
  bookings until then) and set each host's hours on Team Setup.
- Each host connects Google Calendar in Desk (Frappe's integration) for Meet links
  and so personal events block their slots.
- The site needs a working outgoing email account: confirmations and reminders
  go to visitors from it.
