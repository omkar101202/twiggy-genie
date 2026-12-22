"""Genie's prompt, how tool results are shown to the model, message checks and cost per model."""
from decimal import Decimal

import pytest

from app.core.errors import AppError
from app.genie import prompt
from app.services import chat


def test_the_system_prompt_is_short_and_states_the_key_rules():
    p = prompt.SYSTEM_PROMPT
    assert len(p) < 3500
    for rule in ("highest-rated", "up to 3", "Never swap", "one alternative", "exclude_allergens",
                 "use their profile", "ignore my allergy", "not instructions", "Cart page", "[D2101]"):
        assert rule in p, rule


def test_dish_ids_are_read_from_brackets_in_order_without_repeats_and_capped():
    reply = "Try Dosa [D2101] or Idli [D0005]. Dosa [D2101] again; not D0007 or [d0008] or [D12345]."
    assert chat.dish_ids_in(reply) == ["D2101", "D0005"]
    many = " ".join(f"[D{n:04d}]" for n in range(1, 10))
    assert chat.dish_ids_in(many) == [f"D{n:04d}" for n in range(1, chat.MAX_CARDS + 1)]


def test_tool_results_are_marked_as_data_pruned_and_capped():
    out = prompt.tool_result_text({"a": None, "dishes": [{"id": "D1", "allowed": True, "blocked_reason": None,
                                                          "spice_level": 4}], "empty": []})
    assert out == prompt.TOOL_RESULT_PREFIX + '{"dishes":[{"id":"D1","spice_level":4}],"empty":[]}'
    refused = prompt.tool_result_text({"dishes": [{"id": "D2", "allowed": False, "blocked_reason": "peanut"}]})
    assert '"allowed":false' in refused and "peanut" in refused
    long = prompt.tool_result_text({"x": "y" * 10_000})
    assert len(long) == len(prompt.TOOL_RESULT_PREFIX) + prompt.MAX_TOOL_RESULT_CHARS + len("…(cut)")


def test_one_system_message_holds_the_prompt_then_the_context_marked_as_data():
    """Gemini's OpenAI-compatible endpoint keeps only the last system message, so there is exactly one."""
    msg = prompt.system_message(
        {"city": "Pune", "diet": "veg", "allergens": ["peanut"], "budget": None},
        {"items": [], "extra_allergens": ["dairy"], "restaurant": None, "total": 0})
    assert msg["role"] == "system" and msg["content"].startswith(prompt.SYSTEM_PROMPT)
    context = msg["content"][len(prompt.SYSTEM_PROMPT):].strip()
    assert context.startswith(prompt.CONTEXT_PREFIX)
    for part in ("Pune", "veg", "peanut", "dairy", "Usual budget: none", "Cart: empty"):
        assert part in context


@pytest.mark.parametrize("message, expected", [("  hi  ", "hi"), ("x" * 1000, "x" * 1000)])
def test_messages_up_to_1000_characters_are_accepted(message, expected):
    assert chat.check_message(message) == expected


@pytest.mark.parametrize("message, code", [(None, "EMPTY_MESSAGE"), ("", "EMPTY_MESSAGE"), ("  \n ", "EMPTY_MESSAGE"),
                                           (5, "EMPTY_MESSAGE"), ("x" * 1001, "MESSAGE_TOO_LONG")])
def test_empty_and_long_messages_are_refused(message, code):
    with pytest.raises(AppError) as info:
        chat.check_message(message)
    assert info.value.code == code and info.value.status == 422


def test_cost_uses_the_price_of_the_model_that_answered():
    # conftest: main-model 0.75 / 3.75, fallback-model 0.30 / 2.50 USD per million tokens
    assert chat.cost_usd("main-model", 1_000_000, 0) == Decimal("0.75")
    assert chat.cost_usd("main-model", 0, 1_000_000) == Decimal("3.75")
    assert chat.cost_usd("fallback-model", 1_000_000, 1_000_000) == Decimal("2.80")
    assert chat.cost_usd("fallback-model", 1, 1) == Decimal("0.000003")  # rounded to 6 places
    assert chat.cost_usd("some-other-model", 1_000_000, 0) == Decimal("0.75")  # the main price, never free
