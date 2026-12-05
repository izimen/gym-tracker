# CLAUDE.md — Gym Tracker

## Project

CubeFitness Gym Tracker — web app tracking gym occupancy and personal workouts.
Since 2026-12-05 it runs on the home server (laptop-01, `/opt/stacks/gym-tracker`, SQLite via `DB_BACKEND=sqlite`).
The old Cloud Run service is internal-only and Firestore is kept as a copy.

**URL:** https://laptop-01.tail9e15c3.ts.net:8447 (tailnet only)
**Repo:** https://github.com/izimen/gym-tracker

## Stack

- **Backend:** Python 3.12 / Flask / Gunicorn / Firestore
- **Frontend:** Vanilla JS + DOMPurify / Jinja2 templates / CSS (no framework)
- **Infra:** Docker / Cloud Run / GitHub Actions CI/CD
- **Validation:** Pydantic (workout POST), bcrypt (passwords)

## Architecture

```
app.py (415 LOC)         — core: pages, scraper, security headers, CSRF
extensions.py (24 LOC)   — shared: limiter, FIRESTORE_ENABLED, auth helpers
routes/
  auth.py (73 LOC)       — register, login, logout, session
  admin.py (189 LOC)     — user mgmt, data reset, debug, export
  workouts.py (199 LOC)  — CRUD, month, dashboard, strength, progression
  analytics.py (204 LOC) — weekly, heatmap, comparison, best-hours, extended
database.py (1965 LOC)   — Firestore data layer, analytics, account lockout
templates/
  base.html              — shared head, fonts, CSS vars, DOMPurify
  dashboard.html          — main dashboard (extends base)
  index.html             — legacy page (extends base)
  calendar.html          — standalone calendar (extends base)
```

## Key Conventions

- **Blueprints import `extensions` module**, not individual names: `import extensions` then `extensions.FIRESTORE_ENABLED`, `extensions.limiter`, etc.
- **All protected endpoints** use `authFetch()` in JS (adds `credentials: 'same-origin'` + `X-Requested-With: XMLHttpRequest`)
- **Admin endpoints** require `X-Admin-Secret` header, NOT session auth
- **CSRF check** on all POST/PUT/DELETE to `/api/*` — requires `X-Requested-With` header
- **Error responses** use generic messages (`Internal server error`), details logged server-side with `logger.error()`
- **entries_cache** uses atomic dict replacement (full new dict, never `{**old, ...}`)
- **Archive mode:** live counter removed by the club (2026-11); scraper off unless `SCRAPER_ENABLED=1`, occupancy stats use the whole archive (to 2026-08-03)
- **Gym hours:** Mon-Fri 6:00-24:00, Sat-Sun 8:00-20:00 (in `database.py GYM_HOURS`)
- **Polish UI** — all user-facing errors and messages in Polish
- **CSS vars** unified across all pages — canonical values in `base.html`

## Commands

```bash
# Run locally
python app.py

# Run tests
python -m pytest tests/ -v

# Deploy to the home server (Cloud Run deploy workflow is disabled)
git archive main | ssh laptop-01 'cd /opt/stacks/gym-tracker && rm -rf src && mkdir src && tar -x -C src && docker compose up -d --build'
```

## Git

- Commit and push straight to `main` (no PR needed). Force push and deleting `main` are blocked.
- No Co-Authored-By lines.

## Environment Variables (GitHub Secrets)

`SECRET_KEY`, `GYM_URL`, `GYM_EMAIL`, `GYM_PASSWORD`, `ADMIN_SECRET`, `GCP_SA_KEY`, `GCP_PROJECT_ID`

## GCP

- **Project:** gym-tracker-480502
- **Region:** europe-central2
- **Firestore indexes:** composite (user_id+date ASC, user_id+date DESC) on `workouts`
- **Backups:** weekly (Sunday), 14-day retention
- **Billing account:** 01F7FF-EE2A00-817F1D (old one closed → outage 2026-08-03…10-29)
- **Ops / revival notes:** `docs/OPERATIONS.md`

## Audit Status

Full 360 audit completed and implemented. See `AUDIT/` for 16 documents. Key stats:
- 21/23 security findings fixed (0 Critical, 0 High)
- 35 unit tests (incl. `tests/test_scraper.py`) + CI smoke tests
- 3 verification agents confirmed: 16/16 endpoints, 19/19 headers, 27/27 tests PASS

## Do NOT

- Add Co-Authored-By lines to commits
- Use `from extensions import X` in blueprints (use `import extensions` + `extensions.X`)
- Use `{**entries_cache, ...}` pattern (race condition — always replace full dict)
- Return `str(e)` in API error responses (log it, return generic message)
- Use plain `fetch()` for protected endpoints in JS (use `authFetch()`)
