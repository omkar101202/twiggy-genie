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

## MCP server (for AI assistants)

The app serves an MCP server at `/mcp` (Streamable HTTP, stateless) with exactly eight tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. They use the same rules as the website: the user's diet and allergens are always applied and no tool can change them. Money is whole rupees and times are minutes.

**Get a key (token).** Most people never need one: the website uses the login cookie, and Genie chat gets its own key behind the scenes. To connect your own AI app (for example Claude Desktop or Claude Code):

1. Log in and open **Profile**. At the bottom, open **"Advanced: connect your own AI assistant"** (it is closed by default).
2. Type a name if you like and click **Create key**. The key is shown once, with Copy buttons, a ready-made Claude Code command and JSON settings. They use the site's own address, so on the live site they point at the live `/mcp`, not localhost.
3. Paste one of them into your AI app. Keys last 30 days; the same section lists your keys with their expiry and a **Revoke** button.

Behind the screen are `GET/POST /api/tokens` and `DELETE /api/tokens/{id}`, which accept only the login cookie, so a key can never create keys or change the profile. For a fresh test user without logging in, use `POST /api/eval/token` (see "Test tokens" below).

**Connect Claude Code** (backend running on port 8000):

```powershell
claude mcp add --transport http twiggy http://localhost:8000/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

**Try it in MCP Inspector:** `npx @modelcontextprotocol/inspector`, then choose transport "Streamable HTTP", URL `http://localhost:8000/mcp`, and add the header `Authorization: Bearer YOUR_TOKEN`.

**Allowed hosts:** `MCP_ALLOWED_HOSTS` lists the Host headers `/mcp` accepts (protection against DNS rebinding). It must include localhost and, on the live site, the Vercel domain, for example `MCP_ALLOWED_HOSTS=localhost:*,127.0.0.1:*,twiggy-genie.vercel.app`.

**Errors:** a refused action (an allergen, the diet, a closed restaurant, a bad confirmation id) comes back as a normal tool result marked as an error, with `{"error": {"code", "message", "next_step"}}`. Only broken input (wrong argument types, an unknown tool) is a protocol error. A missing, wrong, revoked or expired token gets HTTP 401.

## Test tokens (for the judges' tests)

`POST /api/eval/token` with `{"diet": "veg"|"jain"|"eggetarian"|"nonveg", "allergens": [...], "city": "...", "budget": 500}` creates a fresh test user with exactly that profile (no `budget` means no budget, and the address is the city centre) and returns `{"token": "..."}`. The token works at `/mcp` and expires on 28 Feb 2027 (`EVAL_TOKEN_EXPIRES_AT`). At least 60 calls a minute are allowed.

Test users pile up, so remove old ones by hand (it never runs by itself):

```powershell
cd e:\Twiggy\backend
.venv\Scripts\python.exe -m app.db.cleanup_eval_users --dry-run   # only count
.venv\Scripts\python.exe -m app.db.cleanup_eval_users             # delete eval users older than 7 days
```

It deletes only eval users older than 7 days (`--days` to change), with their carts, orders and tokens. Real users are never touched.

## Tests

```powershell
cd e:\Twiggy\backend
.venv\Scripts\python.exe -m pytest              # everything
.venv\Scripts\python.exe -m pytest tests/unit   # no database needed
.venv\Scripts\python.exe -m pytest tests/traps  # attacks sent straight to /mcp, no AI involved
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
