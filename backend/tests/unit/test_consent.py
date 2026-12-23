"""Which chat messages count as a clear yes (and only those can place, cancel or replace)."""
import pytest

from app.services import consent

YES = [
    "yes", "Yes", "YES!!!", "  yes  ", "yes please", "Yes, please.", "yes thanks", "ok", "okay", "OK!", "sure",
    "yep", "yeah", "yup", "confirm", "confirmed", "confirm order", "place it", "okay place it", "place the order",
    "Place the order please", "place my order", "go ahead", "sure, go ahead", "do it", "yes place it now",
    "ok thanks", "okay, thank you", "haan", "Haan!", "haan please", "haan ji", "ji", "theek hai", "Thik hai",
    "kar do", "order kar do", "haan order kar do please", "kardo", "👍", "👍🏽", "yes 👍",
]

NOT_YES = [
    "yes but make it two", "yes, but make it 2", "ok but no onions", "no", "No thanks", "don't", "dont",
    "wait", "not yet", "hold on", "nahi", "ruko", "abhi nahi", "2", "yes 2", "make it two", "order", "place",
    "do", "it", "thank you", "please", "", "   ", "what is the total?", "yes, and add a coke",
    "cancel", "no, place it later", "yes no", "okay wait",
]

NO = ["no", "No.", "nope", "nah", "no thanks", "wait", "wait a minute", "not yet", "not now", "hold on",
      "nahi", "abhi nahi", "ruko", "don't", "mat karo", "stop"]


@pytest.mark.parametrize("message", YES)
def test_clear_yes(message):
    assert consent.classify(message) == consent.YES
    assert consent.is_clear_yes(message)


@pytest.mark.parametrize("message", NOT_YES)
def test_not_a_yes(message):
    assert not consent.is_clear_yes(message)


@pytest.mark.parametrize("message", NO)
def test_clear_no(message):
    assert consent.classify(message) == consent.NO


@pytest.mark.parametrize("message", ["yes but make it two", "make it two", "what is the total?", "yes 2", ""])
def test_edits_and_questions_are_neither(message):
    assert consent.classify(message) == consent.OTHER


def test_a_final_please_or_thanks_is_ignored_but_not_on_its_own():
    assert consent.words("Yes, please!! Thank you") == ["yes"]
    assert consent.words("Thanks") == []
