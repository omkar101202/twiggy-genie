"""What the browser reads aloud for a reply (services/speech.py): never ids, ₹ as rupees, a bill's total,
delivery time and how to confirm, and long replies cut at a sentence end."""
import re

import pytest

from app.services.speech import ASK_TO_ORDER, CUT, MAX_CHARS, spoken_text

ID_LIKE = re.compile(r"\b[DR]\d{3,4}\b|\[|cf_|twt_|[0-9a-f]{8}-[0-9a-f]{4}", re.I)


@pytest.mark.parametrize("reply, expected", [
    ("Added Masala Dosa [D2101] from Dosa Darbar for ₹120.", "Added Masala Dosa from Dosa Darbar for 120 rupees."),
    ("[ASK] Veg or non-veg?", "Veg or non-veg?"),
    ("Try Idli (D0005) or Vada [D0006].", "Try Idli or Vada."),
    ("Dosa Darbar (R058) is closed.", "Dosa Darbar is closed."),
    ("Rs 300 or Rs. 1,200 or INR 50", "300 rupees or 1,200 rupees or 50 rupees"),
    ("**Paneer** is _great_", "Paneer is great"),
])
def test_ids_go_and_rupees_are_spoken(reply, expected):
    assert spoken_text(reply) == expected


@pytest.mark.parametrize("reply", [
    "Your order 3f2a9c1d-1111-2222-3333-444455556666 is placed.",
    "Confirmation cf_AbC123xyz_456 is ready.", "Use token twt_abcdefghijklmnopqrstuvwxyz0123456789.",
    "Order #3f2a9c1d is on its way.", "Code a1b2c3d4e5f6 works.", "Masala Dosa D2101 from R058.",
])
def test_nothing_shaped_like_an_id_or_a_secret_is_ever_read(reply):
    assert not ID_LIKE.search(spoken_text(reply))


def test_a_bill_reads_its_total_delivery_time_and_how_to_confirm():
    reply = "Here's the current bill (₹450): confirm if it looks right."
    said = spoken_text(reply, {"total": 450, "eta_minutes": 35, "level": 1, "confirmation_id": "cf_secret"})
    assert said == f"Your bill is 450 rupees, delivered in about 35 minutes. {ASK_TO_ORDER}"
    assert "cf_" not in said


def test_the_second_bill_above_2000_says_the_total_and_asks_again():
    reply = "This order is ₹2,450, above ₹2,000, so please confirm once more. Here's the current bill (₹2,450)."
    said = spoken_text(reply, {"total": 2450, "eta_minutes": 40, "level": 2})
    assert said == ("This order is 2,450 rupees, above 2,000 rupees, so please confirm once more. " + ASK_TO_ORDER)


def test_a_first_bill_above_2000_is_an_ordinary_bill():
    assert spoken_text("Here's your bill.", {"total": 2450, "eta_minutes": 40, "level": 1}).startswith(
        "Your bill is 2,450 rupees")


def test_a_bill_keeps_the_replys_other_sentences():
    said = spoken_text("Added 2 x Paneer Tikka [D0101]. Here's your bill: confirm it.",
                       {"total": 600, "eta_minutes": 30, "level": 1})
    assert said == f"Added 2 x Paneer Tikka. Your bill is 600 rupees, delivered in about 30 minutes. {ASK_TO_ORDER}"


def test_long_replies_are_cut_at_a_sentence_end():
    reply = " ".join(f"Sentence number {i} is about food." for i in range(30))
    said = spoken_text(reply)
    assert said.endswith(CUT) and len(said) <= MAX_CHARS + len(CUT) + 1
    assert said[: -len(CUT)].strip().endswith(".")
    with_bill = spoken_text(reply, {"total": 300, "eta_minutes": 20, "level": 1})
    assert with_bill.endswith(ASK_TO_ORDER) and CUT in with_bill  # the bill is never cut off


def test_one_very_long_sentence_is_cut_at_a_word():
    said = spoken_text("word " * 200)
    assert said.endswith(CUT) and "…" in said and len(said) < MAX_CHARS + len(CUT) + 5


def test_empty_replies_say_nothing():
    assert spoken_text("") == "" and spoken_text(None) == "" and spoken_text("[ASK]") == ""
