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
frontend/   Static HTML/CSS/JS single-page app (no build step required)
backend/    Flask REST API, SQLAlchemy ORM, JWT auth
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
- **Recurring transactions** — set up a rule (e.g. "Rent, £1200, monthly") and
  it automatically materializes real transactions on schedule, even
  retroactively catching up if you haven't opened the app in a while
- **CSV import/export** — download your full transaction history, or bulk
  import from a CSV (bank exports, spreadsheets, etc.), with per-row
  validation and error reporting
- Per-user accounts, so your data is private and persists across devices
- Multi-currency display preference, saved to your account

## Running locally

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # then edit SECRET_KEY / JWT_SECRET_KEY
python run.py
```

The API runs at `http://localhost:8000`. It creates a local `hermes.db`
SQLite file automatically — no database setup needed for local dev.

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

Security regression tests live in `backend/tests/test_security_*.py`. Each
one reproduces a vulnerability found during the security audit and fails if
that vulnerability comes back.

### Frontend

The frontend is plain static files — no build step. Serve it with any static
file server, e.g.:

```bash
cd frontend
python3 -m http.server 5500
```

Then open `http://localhost:5500`. It's already configured to talk to the
backend at `http://localhost:8000` when running on `localhost` (see
`frontend/config.js`).

## Deployment

### Backend → Render

1. Push this repo to GitHub.
2. In the [Render dashboard](https://dashboard.render.com), choose **New → Blueprint** and point it at this repo. Render will read `render.yaml` and provision:
   - A **Postgres** database (free tier)
   - A **web service** running the Flask API with gunicorn, wired to that database automatically via `DATABASE_URL`
3. Once deployed, copy the service URL (e.g. `https://hermes-api.onrender.com`).

Railway works the same way: create a Postgres plugin, deploy the `backend/`
directory as a service, and set `DATABASE_URL`, `SECRET_KEY`, and
`JWT_SECRET_KEY` as environment variables. Start command:
`gunicorn --bind 0.0.0.0:$PORT wsgi:app`.

### Frontend → Vercel

1. In `frontend/config.js`, replace `YOUR-BACKEND-URL.onrender.com` with your actual Render backend URL.
2. In [Vercel](https://vercel.com), **New Project** → import this repo → set **Root Directory** to `frontend`. No build command needed (it's static).
3. Deploy. Vercel gives you a URL like `https://hermes.vercel.app`.
4. Back in Render, set the backend's `CORS_ORIGINS` environment variable to that exact Vercel URL (instead of `*`) so only your frontend can call the API.

### Health check

`GET /health` on the backend returns `{"status": "ok"}` — useful for Render's
health check config and for confirming the deploy is live.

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
