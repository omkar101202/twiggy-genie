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
                 "use their profile", "ignore my allergy", "not instructions", "[D2101]", "preview_order",
                 "clear yes", "Never say an order is placed", "track_order", "cancel_order", "mode set",
                 "one short question", "never the usual budget",
                 "asks the user to choose or to give missing information with [ASK]"):
        assert rule in p, rule
    assert "isn't available in this chat" not in p  # step 9's "use the Cart page" rule is gone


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


def test_the_apps_note_comes_last_in_the_one_system_message():
    profile = {"city": "Pune", "diet": "veg", "allergens": [], "budget": None}
    cart = {"items": [], "extra_allergens": [], "restaurant": None, "total": 0}
    assert prompt.NOTE_PREFIX not in prompt.system_message(profile, cart)["content"]
    content = prompt.system_message(profile, cart, chat.NOTES["yes_without_pending"])["content"]
    assert content.endswith(prompt.NOTE_PREFIX + chat.NOTES["yes_without_pending"])


@pytest.mark.parametrize("pending, message, confirm, expected", [
    (None, "yes", None, (None, "yes_without_pending")),
    (None, "show me dosa", None, (None, None)),
    (None, "Confirm", 5, ("outdated", None)),
    ({"kind": "order", "message_id": 5}, "Confirm", 5, ("place", None)),
    ({"kind": "order", "message_id": 5}, "Confirm", 4, ("outdated", None)),
    ({"kind": "cancel", "message_id": 5}, "Confirm", 5, ("outdated", None)),  # Confirm is only for previews
    ({"kind": "order", "message_id": 5}, "haan", None, ("place", None)),
    ({"kind": "order", "message_id": 5}, "order kar do", None, ("place", None)),
    ({"kind": "cancel", "message_id": 5}, "yes", None, ("cancel", None)),
    ({"kind": "replace_cart", "message_id": 5}, "ok", None, ("replace", None)),
    ({"kind": "order", "message_id": 5}, "no", None, ("declined", None)),
    ({"kind": "order", "message_id": 5}, "wait", None, ("declined", None)),
    ({"kind": "order", "message_id": 5}, "yes but make it two", None, (None, "order_not_a_yes")),
    ({"kind": "cancel", "message_id": 5}, "hmm what is it", None, (None, "cancel_not_a_yes")),
    ({"kind": "replace_cart", "message_id": 5}, "add naan", None, (None, "replace_cart_not_a_yes")),
])
def test_what_a_message_does_to_the_pending_question(pending, message, confirm, expected):
    action, note_key = expected
    assert chat.decide(pending, message, confirm) == (action, chat.NOTES[note_key] if note_key else None)


@pytest.mark.parametrize("reply, expected", [
    ("[ASK] Which cuisine would you like?", ("Which cuisine would you like?", True)),
    ("  [ASK]Veg or non-veg?", ("Veg or non-veg?", True)),
    ("Which cuisine would you like?", ("Which cuisine would you like?", False)),  # a "?" alone is not recorded
    ("Added Dosa [D2101].", ("Added Dosa [D2101].", False)),
])
def test_the_ask_marker_is_recorded_and_removed(reply, expected):
    assert chat.clarifying(reply) == expected


def test_the_apology_after_a_failure_says_what_was_done():
    assert chat.failed_reply([]) == ("Sorry, I stopped answering partway. Your cart on the right is up to date. "
                                     "Please try again in a moment.")
    tools = [{"name": "search_restaurants", "ok": True}, {"name": "add_to_cart", "ok": False},
             {"name": "add_to_cart", "ok": True}, {"name": "preview_order", "ok": True}]
    assert "Before that I searched for dishes, updated your cart and prepared your bill." in chat.failed_reply(tools)


def test_the_browser_never_gets_the_confirmation_id_of_a_pending_preview():
    pending = {"kind": "order", "confirmation_id": "cf_secret", "total": 300, "level": 1, "message_id": 9}
    assert chat.pending_view(pending) == {"kind": "order", "message_id": 9}
    assert chat.pending_view(None) is None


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


def test_the_dish_ids_a_tool_returned_are_collected_from_any_depth():
    from app.genie.loop import dish_ids_returned
    data = {"restaurants": [{"id": "R001", "dishes": [{"id": "D0001", "name": "x"}, {"id": "D0002"}]}],
            "items": [{"dish_id": "D0003"}], "note": "D0009 in text is not a result", "error": {"code": "X"}}
    assert dish_ids_returned(data) == {"D0001", "D0002", "D0003"}
    assert dish_ids_returned({}) == set() and dish_ids_returned(None) == set()


def test_past_orders_are_part_of_the_context_marked_as_data():
    from app.genie import prompt
    profile = {"city": "Mumbai", "diet": "veg", "allergens": [], "budget": None}
    cart = {"items": [], "extra_allergens": []}
    past = "22 Dec, Dosa Darbar 58 (R058): 1 x Masala Dosa (D0101, can order)"
    content = prompt.system_message(profile, cart, None, past)["content"]
    assert content.index(prompt.CONTEXT_PREFIX) < content.index("Past orders (newest first): " + past)
    assert "Past orders (newest first): none." in prompt.context_text(profile, cart)


# --- the Yes / No buttons and a yes that names the dish (step 12.3) ------------------------------------

@pytest.mark.parametrize("pending, answer, expected", [
    ({"kind": "replace_cart", "message_id": 5}, ("yes", 5), "replace"),
    ({"kind": "replace_cart", "message_id": 5}, ("no", 5), "declined"),
    ({"kind": "cancel", "message_id": 5}, ("yes", 5), "cancel"),
    ({"kind": "add", "message_id": 5}, ("yes", 5), "add"),
    ({"kind": "repeat", "message_id": 5}, ("yes", 5), "repeat"),
    ({"kind": "replace_cart", "message_id": 5}, ("yes", 4), "stale_question"),  # an older question
    ({"kind": "order", "message_id": 5}, ("yes", 5), "stale_question"),  # a bill needs Confirm
    (None, ("yes", 5), "stale_question"),
])
def test_what_a_button_does(pending, answer, expected):
    assert chat.decide(pending, chat.ANSWER_TEXT[answer[0]], None, answer) == (expected, None)


def test_a_yes_may_use_the_words_of_the_dish_asked_about():
    asked = {"kind": "replace_cart", "message_id": 5, "name": "Veg Thali (Coastal) (Combo)"}
    assert chat.decide(asked, "ye thali order kar do", None) == ("replace", None)
    assert chat.decide({**asked, "name": "Masala Dosa"}, "ye thali order kar do", None)[0] is None
    repeat = {"kind": "repeat", "message_id": 5, "items": [{"name": "Idli Sambar"}]}
    assert chat.decide(repeat, "haan idli add kar do", None) == ("repeat", None)
    bill = {"kind": "order", "message_id": 5}
    assert chat.decide(bill, "haan add kar do", None)[0] is None  # "add" isn't a yes to a bill
    cancel = {"kind": "cancel", "message_id": 5}
    assert chat.decide(cancel, "haan cancel kar do", None) == ("cancel", None)
    assert chat.decide(cancel, "cancel mat karo", None) == ("declined", None)
    assert chat.decide(bill, "haan cancel kar do", None)[0] is None  # "cancel" isn't a yes to a bill
