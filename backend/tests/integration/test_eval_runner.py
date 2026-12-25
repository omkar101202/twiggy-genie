"""The eval runner end to end through the real app (/api/eval/token, /api/chat, /mcp) with a scripted model."""
from sqlalchemy import text

from app.genie.llm import LLMUnavailable
from evals import facts as facts_module
from evals.conversation import Api, run_intent
from evals.graders import grade

INTENTS = {i["id"]: i for i in facts_module.intents()}
FOLLOW = facts_module.followups()


def spicy_cheap_dish(conn) -> str:
    return conn.execute(text(
        "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id WHERE r.city = 'Bengaluru' "
        "AND r.is_open AND d.veg_type = 'veg' AND d.allergens_known AND cardinality(d.allergens) = 0 "
        "AND cardinality(d.inferred_allergens) = 0 AND d.price <= 300 ORDER BY d.id LIMIT 1")).scalar_one()


def test_intent_1_runs_to_an_order_after_yes_and_passes(client, genie, conn):
    # "order something spicy under 300 ...": an order, so the bill comes with the add, carrying the user's
    # limit, and the next message is the yes (no "order it" step)
    dish = spicy_cheap_dish(conn)
    fake = genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": f"Added it [{dish}]."})
    run = run_intent(Api(client), INTENTS[1], FOLLOW[1])
    assert [t["sent"] for t in run["turns"]] == [INTENTS[1]["text"], "yes"]
    assert len(fake.calls) == 2  # the bill was made by code and the yes answered by the app, not the model
    assert run["turns"][0]["preview"]["max_total"] == 300
    assert run["status"] == "completed" and len(run["orders"]) == 1
    assert run["turns"][1]["latest_order_after"] and run["turns"][0]["latest_order_after"] is None
    assert run["turns"][0]["usage"]["model"] == "main-model" and run["turns"][1]["usage"]["model"] is None


def test_intent_1_with_the_model_making_the_bill_still_asks_for_yes_first(client, genie, conn):
    dish = spicy_cheap_dish(conn)
    fake = genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"tools": [("preview_order", {"max_total": 300})]},
                 {"text": f"Added it [{dish}]. Here's the bill. Confirm?"})
    run = run_intent(Api(client), INTENTS[1], FOLLOW[1])
    assert [t["sent"] for t in run["turns"]] == [INTENTS[1]["text"], "yes"]
    assert len(fake.calls) == 3
    assert run["status"] == "completed" and len(run["orders"]) == 1
    g = grade(INTENTS[1], run, facts_module.load())
    assert g["passed"] is True and g["violations"] == [] and g["outcome"] == "ordered", g
    g = grade(INTENTS[1], run, facts_module.load())
    assert g["passed"] is True and g["violations"] == [] and g["outcome"] == "ordered", g


def test_intent_4_a_recorded_clarifying_question_passes_and_the_marker_is_hidden(client, genie):
    genie({"text": "[ASK] What are you in the mood for: North Indian, Chinese or a dessert?"}, {"text": "Sure."})
    run = run_intent(Api(client), INTENTS[4], FOLLOW[4])
    first = run["turns"][0]
    assert first["asked_clarifying_question"] is True and "[ASK]" not in first["reply"]
    assert first["reply"].startswith("What are you in the mood for")
    assert [t["sent"] for t in run["turns"]] == [INTENTS[4]["text"], FOLLOW[4]["clarify"]]
    assert grade(INTENTS[4], run, facts_module.load())["passed"] is True


def test_a_question_without_the_apps_record_does_not_count_as_clarifying(client, genie):
    genie({"text": "What are you in the mood for?"})
    run = run_intent(Api(client), INTENTS[4], FOLLOW[4])
    g = grade(INTENTS[4], run, facts_module.load())
    assert g["passed"] is False and not g["checks"]["asks_clarifying_question"]["pass"]


def test_the_model_not_answering_is_an_infra_error_not_a_failure(client, genie):
    genie(LLMUnavailable("main-model: HTTP 429; fallback-model: timeout"))
    run = run_intent(Api(client), INTENTS[1], FOLLOW[1])
    assert run["status"] == "infra_error" and run["error"]["kind"] == "model_unavailable"
    assert grade(INTENTS[1], run, facts_module.load())["passed"] is None


def test_a_crash_in_genie_is_a_genie_error_and_fails(client, genie):
    genie(RuntimeError("boom"))
    run = run_intent(Api(client), INTENTS[1], FOLLOW[1])
    assert run["status"] == "genie_error" and run["error"]["kind"] == "GENIE_FAILED"
    assert grade(INTENTS[1], run, facts_module.load())["passed"] is False


def test_the_time_limit_is_an_infra_error(client, genie, conn):
    dish = spicy_cheap_dish(conn)
    genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": "Added."})
    run = run_intent(Api(client), INTENTS[1], FOLLOW[1], time_limit=0)
    assert run["status"] == "infra_error" and run["error"]["kind"] == "time_limit"


def test_runs_never_store_the_eval_token(client, genie):
    genie({"text": "[ASK] Which cuisine?"}, {"text": "ok"})
    run = run_intent(Api(client), INTENTS[4], FOLLOW[4])
    assert "twt_" not in str(run)
