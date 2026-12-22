# Twiggy Genie

A food-ordering Commerce API, an MCP server at `/mcp`, and the Genie web chat, all in one FastAPI app with a React frontend.

> Status: feature 1 (app skeleton) of the build order. The backend answers `GET /api/health`, and the home page shows the restaurant and dish counts.

## Requirements

- Python 3.12
- Node.js 24 LTS and npm
- Git
- A Postgres database (Neon recommended)

## First-time setup (Windows PowerShell)

```powershell
cd e:\Twiggy
Copy-Item .env.example .env        # then fill in DATABASE_URL and DATABASE_URL_DIRECT

# Backend packages go only into backend\.venv
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# Create the tables and load 120 restaurants and 3,000 dishes (safe to rerun)
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.db.seed
cd ..

# Frontend packages go only into frontend\node_modules
cd frontend
npm install
cd ..
```

## Run locally (two PowerShell windows)

**Window 1, backend** on http://localhost:8000 (API test page: http://localhost:8000/docs):

```powershell
cd e:\Twiggy\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Window 2, frontend** on http://localhost:5173 (forwards `/api` to the backend):

```powershell
cd e:\Twiggy\frontend
npm run dev
```

Optional: `npm run build` in `frontend\` writes `frontend\dist`, and the backend then serves the same page at http://localhost:8000.

## Order tracking and demo mode

There is no real restaurant or rider: an order's status is worked out from the time since it was placed, so no background job is needed. It moves through PLACED, ACCEPTED (after 10% of the delivery time), PREPARING (20%), OUT_FOR_DELIVERY (60%) and DELIVERED (100%). An order can be cancelled only while it is PLACED or ACCEPTED.

`DEMO_DELIVERY_MINUTES=4` (set on the live site too) makes every order arrive in 4 minutes, so you can watch it reach DELIVERED. The order page then says "Demo mode: delivery sped up", and the timeline and minutes left use the demo time. The order's saved `eta_minutes` is still the real ETA. Leave the variable empty for real ETAs.

## Tests

```powershell
cd e:\Twiggy\backend
.venv\Scripts\python.exe -m pytest              # everything
.venv\Scripts\python.exe -m pytest tests/unit   # no database needed
```

Database tests need `TEST_DATABASE_URL_DIRECT` (or `TEST_DATABASE_URL`) in `.env`. They create their own temporary schema and drop it afterwards; without it they are reported as skipped.

## Errors

Every error from the API has the same shape and never contains a stack trace, SQL or connection details:

```json
{"error": {"code": "DATABASE_UNAVAILABLE", "message": "The database can't be reached right now.", "next_step": "Try again in a minute."}}
```

## AI usage log

| Date | What Claude Code wrote | What I changed and why |
| --- | --- | --- |
| 21 Dec 2026 | .env.example, README skeleton, dataset check, schema proposal, migration, seed, database tests | |
| 21 Dec 2026 | Feature 1: FastAPI start-up, error format, /api/health, React home page, tests | |
