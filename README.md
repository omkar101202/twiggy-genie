# Twiggy Genie

A food-ordering Commerce API, an MCP server at `/mcp`, and the Genie web chat, all in one FastAPI app with a React frontend.

> Status: Phase 0 (setup). The commands below describe the planned layout; they work once the Phase 0 build is in place.

## Requirements

- Python 3.12
- Node.js 24 LTS and npm
- Git
- A Postgres database (Neon dev branch recommended)

## Run locally (Windows PowerShell)

```powershell
# 1. Configuration
Copy-Item .env.example .env        # then fill in DATABASE_URL, DATABASE_URL_DIRECT, SECRET_KEY, LLM_API_KEY

# 2. Backend
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.db.seed            # safe to rerun; expects 120 restaurants, 3,000 dishes
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
cd ..

# 3. Frontend (second terminal)
cd frontend
npm install
npm run dev                         # Vite on http://localhost:5173, proxies /api and /mcp to :8000
```

Production build served by FastAPI: `npm run build` in `frontend/`, then open http://localhost:8000.

## Tests and evals

```powershell
cd backend
.venv\Scripts\python.exe -m pytest tests/unit          # no database needed
# Database rule tests need TEST_DATABASE_URL (direct, non-pooled); they create and drop their own schema.
.venv\Scripts\python.exe -m pytest tests/integration
.venv\Scripts\python.exe -m pytest tests/traps
.venv\Scripts\python.exe -m evals.run
```

## Deploying to Vercel

The same code runs on Vercel. Set every variable from `.env.example` in the Vercel project settings, using Neon's pooled string for `DATABASE_URL`.

## AI usage log

| Date | What Claude Code wrote | What I changed and why |
| --- | --- | --- |
| 21 Dec 2026 | CLAUDE.md, .env.example, README skeleton, dataset check, schema proposal | |
