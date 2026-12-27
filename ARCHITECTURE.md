# Twiggy Genie: architecture

One FastAPI app (`backend/app`) serves three faces from one service layer: the REST API for the website, the MCP server at `/mcp` for AI assistants, and the Genie chat. Every business and safety rule lives in `app/services` and `app/guardrails`; routes, MCP tools and Genie only check input, call a service and format the result.

## System

```mermaid
flowchart LR
    B["Browser<br/>React + Vite + Tailwind"]
    X["Outside AI assistants<br/>Claude, MCP Inspector, judges' tests"]
    subgraph V["Vercel: one Python function in Singapore (server.py → app.main)"]
        R["REST API<br/>/api/*"]
        C["Genie chat<br/>POST /api/chat (streamed)"]
        G["Genie agent loop<br/>app/genie"]
        M["MCP server<br/>/mcp, 8 tools"]
        S["Service layer + guardrails<br/>app/services, app/guardrails"]
    end
    LLM["Gemini<br/>main + fallback model"]
    DB[("Neon Postgres")]

    B -- "login cookie" --> R
    B -- "login cookie" --> C
    X -- "Bearer token" --> M
    C --> G
    G -- "same /mcp, in-process,<br/>per-turn internal key" --> M
    G <-- "OpenAI-compatible API" --> LLM
    R --> S
    M --> S
    S --> DB
```

- **Genie has no private way in.** It is an MCP client of the app's own `/mcp` (`genie/mcp_client.py`), so it passes the same token check, argument validation and tools as any outside assistant. It is offered 7 of the 8 tools: never `place_order`.
- **The model is replaceable.** `genie/llm.py` calls Gemini through its OpenAI-compatible endpoint. On a 429, a 503 or no answer within 20 s, the same request goes to the fallback model.
- **The frontend is served by the same function** after `npm run build`, so the site, API and MCP share one address.

## One order, end to end

1. The user writes "order a masala dosa" in the chat. `services/chat.start_turn` checks the message (length, rate limit, daily spend cap) and spots the order word.
2. Genie asks Gemini, which calls `search_restaurants` and `add_to_cart` through `/mcp`. `services/cart` checks diet, allergens, open restaurant and one restaurant per cart before adding.
3. `preview_order` (`services/orders.preview`) rechecks every rule, computes the total and ETA, and stores a random confirmation id tied to the user, a hash of the cart and the total, valid 10 minutes. If the model didn't call it, code does (`genie/actions.bill_after_add`). The id never reaches the model or the browser trace.
4. The bill card shows. Only the user's very next message can answer it, and `services/consent.py` decides in code whether it is a clear yes.
5. On "yes", code (not the model) calls `place_order` with the stored id. `services/orders.place` locks the confirmation, checks it is unused, unexpired, the user's own and still matches the cart, then creates the order and empties the cart in one transaction. Above ₹2,000 the first call returns `RECONFIRMATION_REQUIRED` and a second, level-2 confirmation is needed.
6. The order's status is worked out from the clock (`services/order_status.py`: PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED). The page follows it through server-sent events, with polling as the fallback.

## Data model

```mermaid
erDiagram
    users ||--o| profiles : has
    users ||--o{ sessions : "logs in with"
    users ||--o{ api_tokens : "owns (MCP)"
    users ||--o| carts : has
    users ||--o{ orders : places
    users ||--o{ conversations : chats
    restaurants ||--o{ dishes : serves
    carts ||--o{ cart_items : holds
    dishes ||--o{ cart_items : "is in"
    carts ||--o{ confirmations : "previewed as"
    confirmations ||--o| confirmations : "level 2 parent"
    confirmations ||--o| orders : "consumed by"
    orders ||--o{ order_items : contains
    restaurants ||--o{ orders : receives
    conversations ||--o{ messages : contains
```

| Table | What it holds | Key rules (enforced by Postgres) |
|---|---|---|
| `users` | email, Argon2 password hash, `is_eval` | email unique and lower-case |
| `profiles` | diet, allergens, budget, address, city, lat/lng | diet in veg/eggetarian/jain/nonveg; city in the 6 dataset cities; clean allergen list |
| `sessions`, `api_tokens` | SHA-256 hashes of login and MCP tokens, expiry (tokens can be revoked) | raw tokens are never stored |
| `restaurants`, `dishes` | the dataset, ids kept (R001, D0001); `raw_description` stored, never returned; `inferred_allergens` from the dish-name check | id formats, rating 0–5, price > 0, spice 0–5; can't be deleted once in an order |
| `carts`, `cart_items` | at most one cart per user (made on first use, one restaurant), quantity, `extra_allergens`, `max_total`, `cutlery`, `notes` | one cart per user; quantity 1–20; notes ≤ 200 chars; emptied, never deleted |
| `confirmations` | random id, cart hash, total, level, expiry, `consumed_at` | level 1 or 2; level 2 must have a parent; one order per confirmation |
| `orders`, `order_items` | total, address, ETA, placed/cancelled time, cutlery, notes; item name and price copied at order time | total > 0; cancel after place; users, restaurants and dishes in an order can't be deleted |
| `conversations`, `messages` | chat history, the pending question, tool trace, tokens, latency, cost | role in user/assistant/tool; counts ≥ 0 |
| `rate_limits` | counters per key and minute | shared by every copy of the app |

Every cart, order, confirmation and conversation query filters on `user_id`; another user's order or confirmation is "not found". Schema changes go only through Alembic (`app/db/migrations`, 5 migrations). The seed (`app/db/seed.py`) loads `backend/data/restaurants.json` then `dishes.json`.

## Confirmation flow and guardrails

- **Yes before ordering:** a preview stores a confirmation id (random, 10 minutes, single use) tied to the user, the cart hash and the total. The hash covers restaurant, items, quantities, prices, address, `max_total`, `extra_allergens`, `cutlery` and `notes`, so any change makes it stale. Fake, expired, reused, stale and other-user ids each fail with their own code (other-user and fake give the same "not found").
- **₹2,000:** above it, a second preview gives a level-2 id that is required to place. Exactly ₹2,000 needs one yes. A limit the user states (`max_total`) blocks previews above it; the profile budget only warns.
- **Diet and allergens:** checked at add, preview and place. Effective allergens = the dataset list + allergens inferred from the dish name; a user's allergen word appearing in the dish name also blocks. Chat-stated allergens only add to the profile, never remove. No tool can change diet or allergens.
- **Closed restaurants** refuse add, preview and place. **One restaurant per cart** unless `replace_cart`, which Genie runs only after a yes.
- **Untrusted text:** restaurant descriptions are stored but never returned; tools build their text from structured fields, and tool results reach the model marked as data.
- **Genie's own limits, in code:** no `place_order` tool; no dish swap, cart replace or cancel without a yes; a `max_total` the user never wrote is ignored; replies naming dishes no tool returned lose those sentences; replies that repeat the prompt are cut (`guardrails/replies.py`).
- **Errors** have one shape for REST and MCP, `{"error": {"code", "message", "next_step"}}`, and never show a stack trace, SQL or connection details.

## Trade-offs

| Decision | Alternative | Why |
|---|---|---|
| One FastAPI app for REST, MCP and Genie | Separate services | One service layer means one copy of every rule; one deployment to run and debug |
| Genie calls the real `/mcp` | Genie calls services directly | Genie gets no shortcut: what the judges' MCP tests check is exactly what Genie uses |
| Rules in code, prompt only guides | Rely on the system prompt | A model can ignore a prompt; the evals caught swaps and made-up dishes that only code could stop |
| Status computed from the clock | Background worker updating orders | Nothing to run on serverless; status is always consistent; demo mode is one env var |
| Vercel + Neon free tiers | A VM or container host | Free, one project, HTTPS by default; costs: cold starts and a 300 s function limit |
| Gemini with an automatic fallback model | One model | The free tier has per-model daily limits; a second model keeps chat working |
| Straight-line distance × 1.3 for ETA | A maps routing API | No external service or key; the dataset has only coordinates |
| Plain SHA-256 for tokens, Argon2 for passwords | Argon2 for both | Tokens have 256 random bits, so a fast hash is safe; passwords are guessable, so they get a slow hash |

## Known limits

- Delivery is simulated: status changes by time (about 4 minutes in demo mode), with no real restaurant or rider. The map's route is approximate.
- Allergens come from the dataset plus the dish-name check, so an allergen missing from both can't be detected.
- The Gemini free tier has daily limits per model; when both models are out, Genie says it is unavailable (the website and MCP keep working).
- No payment step, no group orders, and `open_hours` is information only (`is_open` decides).
- Serverless cold starts can make the first request slow; each live-tracking stream closes before Vercel's 300 s limit and the browser reconnects.
