# Hermes — Cashflow Tracker

Author: Tanmay Singh

A personal finance tracker: log income and expenses, see spending by category,
split bills with others, and now — track recurring transactions and
import/export your data as CSV, all backed by a real API and database with
user accounts.

> **Note on project history:** the original prototype (`docs/index.html`) was
> a single static HTML file storing data in the browser's `localStorage`,
> deployed via GitHub Pages. It's kept here for reference. This upgrade
> replaces it with a proper client/server architecture — the same look and
> feel, but with a real backend, a database, and accounts, so your data
> survives across devices and browsers.

## Architecture

```
frontend/   Static HTML/CSS/JS single-page app (no build step; served by the backend)
backend/    Flask REST API, SQLAlchemy ORM, JWT auth, pytest suite
            SQLite for local dev, Postgres in production (same code, one env var)
docs/       Legacy static prototype (superseded — see note above)
```

**Stack**
- **Backend:** Python + Flask, SQLAlchemy, Flask-JWT-Extended, gunicorn
- **Database:** SQLite locally, PostgreSQL in production (`DATABASE_URL` env var controls this — no code changes needed)
- **Frontend:** Vanilla HTML/CSS/JS (kept dependency-free on purpose, so it deploys anywhere as static files)
- **Auth:** Email + password, hashed with Werkzeug's `generate_password_hash`, JWT bearer tokens for API calls

## Features

- Add/edit/delete income and expenses, browse by month
- Category breakdown and a 6-month income/spend/balance trend chart
- Bill splitting calculator
- **Recurring transactions** — set up a rule (e.g. "Rent, $1200, monthly") and
  it automatically materializes real transactions on schedule, even
  retroactively catching up if you haven't opened the app in a while
- **CSV import/export** — download your full transaction history, or bulk
  import from a CSV (bank exports, spreadsheets, etc.), with per-row
  validation and error reporting
- Per-user accounts, so your data is private and persists across devices
- Multi-currency display preference, saved to your account

## Running locally

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows PowerShell: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

Open **http://localhost:8000**. The backend serves the frontend too, so that
one address is the whole app. It uses a local `hermes.db` SQLite file, so no
database setup is needed. Optional settings go in `backend/.env` (see
`backend/.env.example`).

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

Security regression tests live in `backend/tests/test_security_*.py`. Each
one reproduces a vulnerability found during the security audit and fails if
that vulnerability comes back.

## Deployment (free): Render + Neon

The app deploys as **one Render web service** that serves both the API and the
frontend, backed by a **Neon** Postgres database (Neon's free plan doesn't
expire; Render's free Postgres is deleted after 30 days).

1. **Neon:** create a free project at [neon.com](https://neon.com) and copy its
   connection string (`postgresql://...?sslmode=require`).
2. **Render:** in the [dashboard](https://dashboard.render.com) choose
   **New → Blueprint**, connect this repo, and paste the Neon connection string
   when asked for `DATABASE_URL`. `render.yaml` sets everything else, including
   randomly generated `SECRET_KEY` and `JWT_SECRET_KEY`.
3. Open the service URL Render gives you (e.g. `https://hermes-xxxx.onrender.com`).

In production (`APP_ENV=production`) the app refuses to start if
`SECRET_KEY`, `JWT_SECRET_KEY` or `DATABASE_URL` is missing, rather than
falling back to an insecure default.

## Security

- **Sessions:** the login token lives in an `HttpOnly`, `Secure`,
  `SameSite=Strict` cookie that page JavaScript can't read. Sessions expire
  after 24 hours, and logging out revokes the token on the server.
- **CSRF:** every state-changing request must echo the `csrf_access_token`
  cookie in an `X-CSRF-TOKEN` header (double-submit pattern).
- **Rate limiting:** 5 failed logins per IP and 10 per account per 15
  minutes, 10 sign-ups per IP per hour, and 600 requests per minute overall.
  Over the limit returns `429` with `Retry-After`.
- **Headers:** a strict Content-Security-Policy (scripts only from this
  site), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, and HSTS in
  production. API responses are `Cache-Control: no-store`.
- **Input:** categories and currencies are allowlisted, uploads are capped
  at 2 MB, and all database access goes through the ORM.
- **Dependencies:** Dependabot opens pull requests for vulnerable or
  outdated packages.

Free Render services sleep after 15 minutes without traffic, so the first
visit after a quiet period takes about a minute to load.

### Health check

`GET /health` returns `{"status": "ok"}`. Render uses it to confirm each deploy is live.

## API overview

All endpoints except `/health`, `/api/auth/register`, and `/api/auth/login`
require an `Authorization: Bearer <token>` header.

| Method | Route | Description |
|---|---|---|
| POST | `/api/auth/register` | Create an account |
| POST | `/api/auth/login` | Log in, returns a JWT |
| GET/PUT | `/api/auth/me` | Get/update the current user (e.g. currency) |
| GET | `/api/transactions?year=&month=` | List transactions for a month |
| POST | `/api/transactions` | Create a transaction |
| PUT/DELETE | `/api/transactions/<id>` | Update/delete a transaction |
| GET | `/api/transactions/summary?year=&month=` | Income/expense/category totals |
| GET | `/api/transactions/trend?months=6` | Trailing N months of totals |
| GET | `/api/transactions/export` | Download all transactions as CSV |
| POST | `/api/transactions/import` | Bulk-import transactions from CSV |
| GET/POST | `/api/recurring` | List / create recurring rules |
| PUT/DELETE | `/api/recurring/<id>` | Update (e.g. pause) / delete a rule |
| POST | `/api/recurring/run` | Manually trigger recurring-rule processing |

CSV format (same for export and import):

```csv
date,type,name,category,amount
2026-09-01,income,Salary,,3000.00
2026-09-05,expense,Groceries,food,85.50
```

## Linked Issues

- #1 feat: containerize backend stub — superseded by the real backend above
- #2 feat: build FastAPI backend — built with Flask instead (see rationale in code review discussion)
- #3 feat: build React frontend — built as a dependency-free static SPA instead, to keep deployment simple; can be ported to React later without touching the API
