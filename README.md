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

## Genie chat

Open **🧞 Genie** in the header. Genie searches, opens menus, fills your cart, shows you the bill, places the order after your yes, tracks it and cancels it. The cart panel next to the chat always shows the real cart (reloaded from `GET /api/cart` after every cart tool).

**Ordering in the chat (the yes check).** The model can't place an order: it has no `place_order` tool. When you want to order, Genie calls `preview_order` and the bill appears as a card with **Confirm** and **Edit**. Only your very next message counts as the answer:

- A clear yes places it: "yes", "yes please", "ok", "sure", "yep", "yeah", "place the order", "confirm order", "go ahead", "haan", "haan please", "theek hai", "kar do", "order kar do" or 👍. Case, punctuation, extra spaces and a final "please" or "thanks" don't matter. The check is code ([backend/app/services/consent.py](backend/app/services/consent.py)), not the model, and these answers get a fixed reply without calling the model.
- "no", "wait", "not yet" or "hold on" places nothing. Anything else ("yes but make it two", a number, another question) is not a yes: it goes to the model, and the bill no longer counts. Genie makes the change and shows a new bill.
- **Confirm** works only on the current bill. On an older card it places nothing and shows the current bill instead. If the cart changed after the bill (for example on the Cart page), a yes shows the new bill instead of placing the old one.
- Above ₹2,000 the first yes shows the bill again with "confirm once more", and a second yes places it. Exactly ₹2,000 needs one yes.
- "Cancel my order" and replacing a cart that holds another restaurant's dishes work the same way: Genie asks, and only your yes in the next message does it.

When the app places or cancels after your yes, the step under the reply says "Placed after your confirmation" (or "Cancelled after your confirmation"). Confirmation ids stay on the server: the model, the trace, the events and `GET /api/chat` never contain them. After placing, an order card in the chat follows the order live, like the order page.

Dishes Genie mentions appear as cards under its reply, with photo, restaurant, price, rating, spice and an Add button. Genie writes each dish's id in brackets, and the server builds the card from the database for that id, checked for you like a menu. So a price or rating on a card never comes from the model's text. Under each reply, a short line shows what Genie did ("Searched “paneer”", "Updated your cart"). The full trace (tool name, inputs, result and time) is for developers: tick **Developer view** in the Genie header (off by default, remembered by the browser), then **Details** under a reply. The trace is always saved with the reply and returned by `GET /api/chat`.

- **How it works:** Genie is an MCP client of `/mcp`. Each message gets its own hidden key, valid 10 minutes and deleted when the reply ends, so it goes through the same token check and tools as any outside assistant. These keys never show in your key list or count toward the 10-key limit. The model never gets a private route to the database, and every safety rule is enforced by the tools, not by the prompt.
- **What the model is told:** [backend/app/genie/prompt.py](backend/app/genie/prompt.py), one short file. It sees the last 20 messages, short tool results marked as data, and never a restaurant description.
- **API:** `POST /api/chat` with `{"message": "..."}` streams server-sent events: `start`, `text`, `tool_call`, `tool_result`, `cart_updated`, then `done` or `error`. `{"new_conversation": true}` starts an empty conversation. `{"confirm_preview": <reply id>}` is the Confirm button. `done` carries the saved reply (with `dishes`, `preview` and `order` cards) and `pending`, what your next message may say yes to (`{"kind": "order"|"cancel"|"replace_cart", "message_id"}` or null). `GET /api/chat` returns the latest conversation and its `pending`. Both accept the login cookie or `Authorization: Bearer <token>`, including eval tokens.
- **Limits:** messages of at most 1,000 characters; `CHAT_RATE_PER_MINUTE` (20) messages a minute per user; at most 8 model steps a message. All users together may spend `LLM_DAILY_SPEND_CAP_USD` ($2) a day, counted from the cost saved with each reply; once reached, Genie says so and the rest of the site keeps working. If Gemini fails, you get a friendly message and nothing half-finished is saved; if it fails after Genie already did something, the saved reply says what was done ("Before that I updated your cart").
- **Models:** `LLM_MODEL=gemini-3.6-flash`, with `LLM_FALLBACK_MODEL=gemini-3.5-flash-lite` used on a 429, a 503 or no answer within 20 seconds. A model that failed is skipped for 1 minute (5 after a quota error) so replies don't wait for it each time.
- **Cost:** each saved reply records the model that answered, its tokens and its cost at that model's list price, even on the free tier. Prices used, in USD per million tokens (Google's list prices, checked 22 Dec 2026): gemini-3.6-flash $0.75 input / $3.75 output, gemini-3.5-flash-lite $0.30 / $2.50. **gemini-3.6-flash doubles to $1.50 / $7.50 on 1 Jan 2027**, so update `LLM_PRICE_INPUT_PER_MTOK` and `LLM_PRICE_OUTPUT_PER_MTOK` then.

## Test tokens (for the judges' tests)

`POST /api/eval/token` with `{"diet": "veg"|"jain"|"eggetarian"|"nonveg", "allergens": [...], "city": "...", "budget": 500}` creates a fresh test user with exactly that profile (no `budget` means no budget, and the address is the city centre) and returns `{"token": "..."}`. The token works at `/mcp` and `/api/chat` and expires on 28 Feb 2027 (`EVAL_TOKEN_EXPIRES_AT`). At least 60 calls a minute are allowed.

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

Genie's tests use a scripted fake model, so they never call Gemini. One optional check calls the real Gemini with the key in `.env` (it uses free-tier quota):

```powershell
$env:RUN_LIVE_GEMINI = "1"; .venv\Scripts\python.exe -m pytest tests/live -q; Remove-Item Env:RUN_LIVE_GEMINI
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
