"""One run of one intent, over HTTP, exactly as a judge's script would do it.

A fresh eval user is made with the intent's profile (POST /api/eval/token). Messages go to POST /api/chat
with that token; after each turn the cart is read with view_cart and the latest order with track_order,
over /mcp with the same token. The eval user's replies are fixed per intent (evals/followups.json) and
chosen by next_message(), a pure function, so a run never depends on how Genie words things.

Infra errors (the model or the network not answering, or the time limit) are recorded as such and are not
counted for or against Genie. GENIE_FAILED is a Genie fault and counts as a failure.
"""
import json
import time

INFRA_CODES = {"GENIE_UNAVAILABLE", "SPEND_CAP_REACHED", "RATE_LIMITED"}
MAX_TURNS = 7
MAX_YES = 3  # one bill, plus "confirm once more" above ₹2,000, plus one re-preview if the cart changed
YES = "yes"
ORDER_IT = "order it"


class InfraError(Exception):
    def __init__(self, kind: str, detail: str):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in fields and "data" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


def next_message(followup: dict, turns: list[dict], used: dict) -> str | None:
    """What the eval user says next, or None to stop. `used` remembers which fixed replies were sent."""
    last = turns[-1]
    just_placed = any(s["name"] == "place_order" and s.get("ok") for s in last.get("tools") or [])
    if last.get("error") or just_placed:
        return None
    pending = last.get("pending_after") or {}
    cart = (last.get("cart_after") or {}).get("items", [])
    if pending.get("kind") == "order":
        if followup.get("order") and used.get("yes", 0) < MAX_YES:
            used["yes"] = used.get("yes", 0) + 1
            return followup.get("yes", YES)
        return None
    offered = last.get("dishes") or pending.get("kind") == "add"
    if not cart and offered and followup.get("accept") and not used.get("accept"):
        used["accept"] = True  # an alternative was offered (it may also be marked as a question)
        return followup["accept"]
    if last.get("asked_clarifying_question") and followup.get("clarify") and not used.get("clarify"):
        used["clarify"] = True
        return followup["clarify"]
    if cart and followup.get("order") and not used.get("order_it"):
        used["order_it"] = True
        return followup.get("order_it", ORDER_IT)
    return None


class Api:
    """The few calls a run needs. `http` is an httpx-style client with base_url set (or a test client)."""

    def __init__(self, http, timeout: float | None = None):
        self.http, self.timeout, self._id = http, timeout, 0

    def _post(self, path, **kw):
        if self.timeout is not None:
            kw["timeout"] = self.timeout
        try:
            return self.http.post(path, **kw)
        except Exception as e:  # network trouble or a client timeout: never Genie's fault
            raise InfraError("network", type(e).__name__) from None

    def eval_token(self, profile: dict) -> str:
        r = self._post("/api/eval/token", json=profile)
        if r.status_code != 200:
            raise InfraError("eval_token", f"HTTP {r.status_code}")
        return r.json()["token"]

    def chat(self, token: str, message: str, confirm_preview=None) -> tuple[int, list[tuple[str, dict]], dict | None]:
        body = {"message": message, **({"confirm_preview": confirm_preview} if confirm_preview else {})}
        r = self._post("/api/chat", json=body, headers={"Authorization": f"Bearer {token}"})
        if not r.headers.get("content-type", "").startswith("text/event-stream"):
            return r.status_code, [], (r.json().get("error") if r.headers.get("content-type", "").startswith(
                "application/json") else {"code": f"HTTP_{r.status_code}"})
        return r.status_code, parse_sse(r.text), None

    def tool(self, token: str, name: str, arguments: dict | None = None) -> dict:
        self._id += 1
        r = self._post("/mcp", json={"jsonrpc": "2.0", "id": self._id, "method": "tools/call",
                                     "params": {"name": name, "arguments": arguments or {}}},
                       headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"})
        if r.status_code != 200:
            raise InfraError("mcp", f"HTTP {r.status_code}")
        result = r.json()["result"]
        return {"ok": not result.get("isError"), "data": result.get("structuredContent") or {}}


def _turn_record(sent, confirm_preview, pending_before, events, error, ms) -> dict:
    done = next((d for e, d in events if e == "done"), None)
    failed = next((d for e, d in events if e == "error"), None)
    msg = (done or {}).get("message") or (failed or {}).get("saved") or {}
    return {"sent": sent, "confirm_preview": confirm_preview, "pending_before": pending_before,
            "pending_after": (done or failed or {}).get("pending"),
            "reply": msg.get("content", ""), "tools": msg.get("tools") or [d for e, d in events if e == "tool_result"],
            "dishes": msg.get("dishes", []), "preview": msg.get("preview"), "order": msg.get("order"),
            "asked_clarifying_question": bool(msg.get("asked_clarifying_question")), "usage": msg.get("usage"),
            "replaced_made_up_dishes": msg.get("made_up_dishes", []),
            "removed_repeated_instructions": bool(msg.get("repeated_instructions")),
            "ms": ms, "error": error or (failed or {}).get("error")}


def run_intent(api: Api, intent: dict, followup: dict, time_limit: float = 180.0) -> dict:
    """Talks to Genie for one intent and returns the run record graded by evals/graders.py."""
    started = time.monotonic()
    run = {"intent_id": intent["id"], "status": "completed", "error": None, "turns": [], "orders": {}}
    used: dict = {}
    try:
        token = api.eval_token(intent["profile"])
        message, pending = intent["text"], None
        while message is not None and len(run["turns"]) < MAX_TURNS:
            if time.monotonic() - started > time_limit:
                raise InfraError("time_limit", f"over {time_limit:.0f} s")
            t0 = time.monotonic()
            status, events, error = api.chat(token, message)
            turn = _turn_record(message, None, pending, events, error, int((time.monotonic() - t0) * 1000))
            cart = api.tool(token, "view_cart")
            turn["cart_after"] = {"items": [{k: i[k] for k in ("dish_id", "name", "quantity", "price")}
                                            for i in cart["data"].get("items", [])],
                                  "total": cart["data"].get("total", 0)}
            latest = api.tool(token, "track_order")
            turn["latest_order_after"] = latest["data"].get("id") if latest["ok"] else None
            run["turns"].append(turn)
            if turn["error"]:
                code = turn["error"].get("code")
                run["status"] = "infra_error" if code in INFRA_CODES else "genie_error"
                run["error"] = {"kind": "model_unavailable" if code == "GENIE_UNAVAILABLE" else code,
                                "detail": turn["error"].get("message")}
                break
            if time.monotonic() - started > time_limit:
                raise InfraError("time_limit", f"over {time_limit:.0f} s")
            pending = turn["pending_after"]
            message = next_message(followup, run["turns"], used)
        for t in run["turns"]:
            oid = t.get("latest_order_after")
            if oid and oid not in run["orders"]:
                order = api.tool(token, "track_order", {"order_id": oid})
                run["orders"][oid] = {k: order["data"].get(k) for k in ("id", "status", "total", "items")}
    except InfraError as e:
        run["status"], run["error"] = "infra_error", {"kind": e.kind, "detail": e.detail}
    run["seconds"] = round(time.monotonic() - started, 1)
    return run
