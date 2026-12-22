# me.alaahady.com: hologram business cards

Tap an NFC card or scan a QR code: a glowing hologram of the person says hello, answers up to four
questions, can be placed in your room with AR, and saves their contact in one tap. Alaa's own card is
the showcase at `/alaa`; anyone can sign up and make theirs at `me.alaahady.com/<name>`.

Built by Advanced Management Solutions (AMS). Architecture, data model and API: [SPEC.md](SPEC.md).

## What's here

| Folder | What |
|---|---|
| `backend/` | Django 6.1 platform: cards, dashboard, login (email, Google, Microsoft, LinkedIn, Facebook, passkeys, TOTP), ALTCHA, Stripe, admin panel, policy pages |
| `media/alaa/` | Alaa's showcase videos and photo (loaded at start-up) |
| `tools/nfc-writer-windows/` | Windows NFC writer (.exe) for ACR122U / ACR1252U readers |
| `tools/nfc-writer-mobile/` | Android / iPhone NFC writer (Expo) |
| `index.html` + `build.py` | The original single-page card (GitHub Pages backup) |

## Run locally

```
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python manage.py migrate        (uses SQLite, DJANGO_DEBUG=1)
.venv\Scripts\python manage.py createcachetable
.venv\Scripts\python manage.py seed_alaa
.venv\Scripts\python dev.py                   http://127.0.0.1:8766
.venv\Scripts\python -m pytest
```

Video uploads need `ffmpeg` and `ffprobe` on PATH. With Docker instead: copy `.env.example` to `.env`,
fill `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD`, then `docker compose up --build`.

## Deploy on the AMS VPS (Coolify + Caddy)

The platform needs PostgreSQL, so it runs as a **Docker Compose** resource (web + db), not the single
Dockerfile app that serves the old page today.

1. Coolify > your project > **+ New > Public Repository** `https://github.com/alaahadyhostinger/me`,
   branch `main` (after this branch is merged), build pack **Docker Compose**, file `/docker-compose.yml`.
2. On the **web** service set the domain `https://me.alaahady.com:8000` (Coolify routes 443 to the
   container's port 8000 and Caddy gets the certificate).
3. **Environment Variables**: generate and paste `DJANGO_SECRET_KEY` (50+ random characters) and
   `POSTGRES_PASSWORD`; add `SMTP_PASSWORD` for noreply@amsol.ca. Optional now, needed for the
   features: Google / Microsoft / LinkedIn / Facebook client IDs and secrets, Stripe keys and price IDs.
4. Remove `me.alaahady.com` from the old Dockerfile app (or stop it), then **Deploy** the new resource.
   The first start migrates the database and creates `/alaa`.
5. Sign in with Google as `alaahady.hostinger@gmail.com` to become super admin (`/admin/`).

### Callback URLs to register

| Provider | Redirect / webhook URL |
|---|---|
| Google | `https://me.alaahady.com/accounts/google/login/callback/` |
| Microsoft (Entra ID) | `https://me.alaahady.com/accounts/microsoft/login/callback/` |
| LinkedIn (Sign In with LinkedIn using OpenID Connect) | `https://me.alaahady.com/accounts/oidc/linkedin/login/callback/` |
| Facebook | `https://me.alaahady.com/accounts/facebook/login/callback/` |
| Stripe webhook (events: `customer.subscription.created/updated/deleted`, `invoice.paid`) | `https://me.alaahady.com/billing/webhook` |

Deploys are manual: push to `main`, then **Redeploy** in Coolify (or add Coolify's deploy webhook to
GitHub later for automatic deploys).
