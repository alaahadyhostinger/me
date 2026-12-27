# me.alaahady.com · Hologram card platform: spec

## Architecture

```
Phone (NFC tap / QR scan) ──https──> Caddy (Coolify proxy, TLS) ──> web: Django 6.1 + gunicorn ──> db: PostgreSQL 17
                                                                         │  /data/media volume (uploads)
                                                                         └─ ffmpeg (video conversion)
Windows NFC Writer (.exe) ── writes https://me.alaahady.com/<slug> to NTAG213/215/216
Mobile NFC Writer (Expo)  ── signs in via /_allauth/app/v1, reads /api/me/cards, writes NDEF
```

- **One Django project** (`backend/`), server-rendered pages, no front-end build step.
  - `accounts`: user model, plans, ALTCHA, super admin, admin panel, activity log, feature flags.
  - `cards`: cards, videos, Q&A, socials, stats, public viewer, dashboard, vCard, QR, mobile API.
  - `billing`: Stripe Checkout (embedded), customer portal, webhook, payments.
  - `core`: landing, About, policy pages, sitemap, robots, health, rate limits, log redaction.
- **Hologram viewer**: `static/hologram/hologram.js` draws the card's video onto a canvas as dots
  (backdrop keyed out, brand colour, scan lines, flicker, dust, projector disc and beam). Its settings
  come from the page as JSON (`#card-config`). The same file powers every card.
- **Theme and language**: client-side only (`localStorage` keys `ams.theme`, `ams.lang`), one shared
  state for header and footer, no URL prefixes. 6 AMS themes, 6 languages, Arabic right-to-left
  (`static/js/i18n.js`).
- **Login**: a window over the current page that talks to django-allauth's JSON API (`/_allauth/browser/v1`).
  Email + password, Google, Microsoft, LinkedIn (OpenID Connect), Facebook, passkeys (WebAuthn), TOTP and
  recovery codes. ALTCHA (self-hosted proof of work) guards sign-in, sign-up, forgot and reset password.
- **Payments**: Stripe embedded Checkout inside a payment window; plan changes come only from the webhook.

## Data model

| Model | Key fields |
|---|---|
| `accounts.User` | email (unique, login), role (user/admin), plan (free/pro/team), plan_source (default/stripe/admin), max_cards_override, max_questions_override, suspended, stripe_customer_id, stripe_subscription_id, admin_from_env |
| `accounts.AltchaUse` | signature (PK), expires_at: each solved check is accepted once |
| `accounts.ActivityLog` | created, actor, target, action, detail (no personal data) |
| `accounts.FeatureFlag` | key, enabled, description (e.g. `signups-closed`) |
| `cards.Card` | owner, slug (unique, reserved words blocked), published, full_name, title, company, bio, phone, email, website, photo, brand_color, backdrop_color, key_threshold, feet_at, save_contact_cue |
| `cards.Video` | card, kind (idle/greeting/answer1-4, unique per card), file, status, duration |
| `cards.Question` | card, position 1-4, label |
| `cards.SocialLink` | card, kind, url, label, position |
| `cards.DailyStat` | card, day, kind (view/hear/vcf/social/question/ar/qr), detail, count: counters only |
| `billing.Payment` | user, stripe_invoice_id (unique), amount (cents), currency, plan, status |

## Plans (`accounts/plans.py`)

| | Free | Pro | Team |
|---|---|---|---|
| Cards | 1 | 1 | 10 |
| Q&A answers | 2 | 4 | 4 |
| Brand colour, analytics, no badge, AI generation | no | yes | yes |

Admins can override limits per user in the admin panel. Admin accounts get everything.

## URLs

| Path | What |
|---|---|
| `/` | Landing (live `/alaa` demo in a phone frame, how it works, pricing) |
| `/<slug>` | Public hologram card |
| `/<slug>/contact.vcf`, `/<slug>.vcf` | vCard 3.0 with photo, served inline as `text/vcard` |
| `/<slug>/qr.png` (`?download=1`), `/<slug>/qr.svg` | QR code (error correction Q) |
| `/dashboard/` | Card list, new card, plan, billing |
| `/dashboard/cards/<id>/` | Profile, socials, Q&A, look, media upload, QR, delete |
| `/dashboard/cards/<id>/stats/` | 30-day counters (Pro) |
| `/dashboard/security/` | Passkeys, authenticator app, password, connected accounts |
| `/admin/` | Admin panel: overview (users, plans, income, usage), users (plan, limits, suspend), cards, payments, flags, activity |
| `/about/`, `/privacy/`, `/cookies/`, `/terms/`, `/refunds/`, `/membership/`, `/accessibility/`, `/disclaimer/` | About and policy pages |
| `/sitemap.xml`, `/robots.txt`, `/healthz` | SEO and health |

### JSON API

| Method and path | Auth | Body / result |
|---|---|---|
| `GET /api/altcha/challenge` | none, 60 per 10 min per IP | signed challenge |
| `POST /api/e/<slug>` | none (beacon), 60/min per IP | `{"k": "hear"|"vcf"|"social"|"question"|"ar", "d": "detail"}` |
| `GET /api/slug-check?slug=&card=` | none | `{"ok", "message", "url"}` |
| `GET /api/me/cards` | session or `X-Session-Token` | `{"email", "plan", "cards": [{"slug", "name", "url", "published", "qr_png"}]}` |
| `POST /billing/checkout` | session | `{"plan": "pro"|"team"}` returns `{"clientSecret"}` |
| `POST /billing/webhook` | Stripe signature | subscription created/updated/deleted, invoice.paid |
| `/_allauth/browser/v1/...` | session + CSRF | allauth headless: login, signup, password request/reset, 2fa/authenticate, webauthn/login, email/verify |
| `/_allauth/app/v1/...` | session token | the same, for the mobile app |

## Media pipeline

Upload goes to ffprobe (must be video, 60 s or shorter) and then ffmpeg:
- Scaled to fit 360x640, H.264 CRF 23, 30 fps, AAC 96k (no audio for idle), `+faststart`, metadata stripped.
- Photos are squared to 600x600 JPEG with EXIF removed.
- Files are served by Django with HTTP Range support (iPhones need it) and long cache headers. File names are random.

## Security and privacy

- CSP with nonces (Django 6 built-in); `frame-ancestors 'none'` except card pages (`'self'`, for the landing demo).
- HSTS, nosniff, Referrer-Policy, Permissions-Policy `camera=(self)`, COOP, secure cookies, CSRF on all forms and the login API.
- Rate limits on public endpoints (IP hashed in cache, never stored); allauth rate limits on login, sign-up and reset.
- Log filter masks emails and phone numbers. Card visitors get no cookies; stats are day counters only.
- The super admin (`SUPER_ADMIN_EMAIL`) is admin only after a verified Google sign-in; password sign-up for that address is refused.
