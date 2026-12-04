# Delphi

Delphi is an AI-powered student productivity assistant developed by a team at the Claremont Colleges.

## Repository Structure

- frontend/ - Next.js and TypeScript application
- backend/ - Python and FastAPI application
- backend/app/api/ - API endpoints
- backend/app/core/ - Backend configuration
- backend/app/repositories/ - Database queries
- backend/app/schemas/ - Request and response schemas
- backend/alembic/ - Database migrations
- backend/app/services/memory/ - Memory retrieval
- backend/app/services/imports/ - Note ingestion
- backend/app/services/recommendations/ - Recommendation logic
- docs/ - Shared technical documentation
- shared/fixtures/ - Shared sample data

## Technology Stack

- Frontend: Next.js and TypeScript
- Backend: Python and FastAPI
- Database: PostgreSQL
- Memory: Python-based retrieval
- Recommendations: Python-based prototype

## Getting Started

> **Local development only.** There is no login. The API trusts an `X-Dev-User` header
> that selects a fictional dev user. It is not authentication, so never expose the API
> publicly. All data is synthetic (the fictional student "Alex", see
> [docs/demo-student.md](docs/demo-student.md)).

### 1. Prerequisites

- Python 3.11 or newer
- Node 20.9 or newer and npm (Next.js 16 requires it)
- PostgreSQL 14 or newer, through Homebrew or Docker. The exact install and
  `createuser`/`createdb` commands for both are in
  [backend/HANDOFF.md](backend/HANDOFF.md#prerequisites), so they are not repeated here.

Create two databases owned by the role `delphi` (password `delphi_dev`, a local
placeholder): `delphi` for development and `delphi_test` for tests. Tests refuse any
database whose name does not end in `_test`.

### 2. Backend

From the repository root:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # DATABASE_URL, TEST_DATABASE_URL, CORS_ALLOW_ORIGINS
alembic upgrade head            # creates the tables
python -m app.seed              # dev-user-1 (sample tasks, interests) and an empty dev-user-2
uvicorn main:app --reload --port 8000
```

Check it: `curl http://localhost:8000/health` returns `{"status":"ok","database":"ok"}`.
Interactive API docs are at http://localhost:8000/docs.

### 3. Load the fictional notes

In a second terminal, with the API running and the virtualenv active (from `backend/`):

```bash
python -m app.services.imports.load_notes
```

It posts the 25 notes in `backend/test_data/notes/` as `dev-user-1` and prints
created, skipped and failed counts. Running it again creates nothing new. Use
`--base-url http://localhost:<port>` if the API is not on 8000, `--header "X-Dev-User: dev-user-2"`
to load for another user, and `--dry-run` to preview.

### 4. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local      # NEXT_PUBLIC_API_URL must match the backend port
npm run dev                     # http://localhost:3000
```

Open http://localhost:3000. Today calls `POST /recommendations/generate` on load and on
Refresh and shows at most one study card and one discovery card. Tasks and Notes list and
create saved rows.

- **Dev user.** `NEXT_PUBLIC_DEV_USER` sets the default (`dev-user-1` or `dev-user-2`). The
  top bar also has a "Dev user (local only)" selector that reloads the page. Pick
  `dev-user-2` to see the empty state ("Add a task or interest to get suggestions") and to
  confirm that no page shows `dev-user-1`'s data.
- **Fixture mode.** `NEXT_PUBLIC_USE_FIXTURES=true` shows a fixture, visibly labeled
  "Sample data". With `false` (the default) the app talks only to the live API and never
  falls back to fixtures.

### 5. Tests

Backend, from `backend/` with the virtualenv active and `delphi_test` created:

```bash
pytest                                   # same as: pytest test_main.py tests/ test_recommendations_api.py
pytest tests/test_live_smoke.py -v       # the full MVP loop on the _test database
```

Recommendation engine unit tests (no database), from the repository root:

```bash
backend/.venv/bin/python -m unittest backend.app.services.recommendations.test_engine
```

Frontend, from `frontend/`:

```bash
npm run lint && npm run build
```

### Environment variables

Every variable, with its default, is listed in [.env.example](.env.example). The real files
are `backend/.env` and `frontend/.env.local`; neither is committed.

### Troubleshooting

- **The browser says the request was blocked (CORS).** The API only allows the origins in
  `CORS_ALLOW_ORIGINS` (default `http://localhost:3000`). If the frontend runs on another
  port, add that origin to `backend/.env` (comma-separated) and restart uvicorn.
- **Today or Tasks cannot reach the API.** `NEXT_PUBLIC_API_URL` in `frontend/.env.local`
  must match the uvicorn port. Restart `npm run dev` after editing it.
- **`Refusing to run tests against database ...`.** `TEST_DATABASE_URL` must name a database
  ending in `_test`. Tests never read `DATABASE_URL`.
- **`address already in use`.** Another process holds the port. Pick a free one (`--port`
  for uvicorn, `-p` for `npm run dev`) and keep the two settings above in step.
- **`503 Recommendation catalog unavailable`.** `shared/fixtures/resources.json` is missing
  or invalid. The message names the file and the problem.

## Development Workflow

See CONTRIBUTING.md.

Each developer works on a separate branch and opens a pull request before merging into main.

## Project history

### Week 1 goals

- Runnable backend API
- Basic note and task persistence
- Memory retrieval prototype
- Markdown ingestion prototype
- Recommendation prototype
- Frontend skeleton
- Basic integration smoke test

The full application is not expected to be complete during Week 1.
