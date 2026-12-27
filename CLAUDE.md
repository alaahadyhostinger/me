# Repo guide (me.alaahady.com)

Hologram business-card platform for Advanced Management Solutions (AMS). Follow the `amsol_skill`
conventions (6 themes, 6 languages, login/payment windows, ALTCHA, admin panel, Canadian policy pages,
Coolify + Caddy), except the stack: this project is **Django**, by the owner's choice, not Next.js.

## Layout

- `backend/`: Django project (see SPEC.md). Run locally: `cd backend && .venv\Scripts\python dev.py` (port 8766).
  Tests: `cd backend && .venv\Scripts\python -m pytest` (needs ffmpeg on PATH for the video test).
- `backend/static/hologram/`: the dot-hologram viewer shared by every card. Keep it framework-free.
- `media/alaa/`: Alaa's showcase media, loaded by `manage.py seed_alaa` (runs on every container start, idempotent).
- `tools/nfc-writer-windows/`: Python + pyscard + ndeflib + tkinter, `build.bat` makes the .exe.
- `tools/nfc-writer-mobile/`: Expo (React Native) NFC writer.
- `index.html`, `build.py`, `Dockerfile.static`, `nginx.conf`, `.github/workflows/deploy.yml`: the original
  single-page card, still deployed to GitHub Pages as a backup.
- Personal raw footage and photos in the repo root are git-ignored (whitelist `.gitignore`). Never commit them.

## Rules

- Secrets only in Coolify > Environment Variables (`.env.example` lists them, empty). Never invent keys.
- Never log personal data; `core.logging.RedactPII` masks emails and phones, keep it on every handler.
- Card pages must stay cookie-free for visitors, and stats stay counters only (no IPs, no IDs).
- New platform URLs must be added to `RESERVED_SLUGS` in `cards/models.py` so no card can take them.
- Any new user-facing string in header, footer, login, landing or card viewer gets a `data-i18n` key in all six
  languages in `static/js/i18n.js`.
- Plan-gated features ask `user.entitlements()`; never check `plan` strings in views.
- Videos must stay faststart H.264; go through `cards.media.process_video`.
