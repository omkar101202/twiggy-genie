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


# --- Hinglish and Hindi script (step 12.3) -------------------------------------------------------------

HINGLISH_YES = ["ha", "ha kar do", "Ha, kar do", "haan ji", "haanji", "bilkul", "chalo", "chalo theek hai",
                "ye order kar do", "isko order kar do", "kar dijiye", "order karo", "haan place karo", "jee",
                "हाँ", "हां", "जी", "हाँ कर दो", "ठीक है"]
HINGLISH_NOT_YES = ["ha but do kar do", "haan 2 kar do", "haan, 2 kar do", "ye thali nahi", "haan lekin baad mein",
                    "cancel mat karo", "mat karo", "order mat karo", "nahi kar do", "kuch aur dikhao", "thali",
                    "ye thali order kar do",  # "thali" counts only when the question is about a thali
                    "haan cancel kar do", "haan add kar do",  # "cancel" / "add" count only for those questions
                    "हाँ लेकिन", "मत करो"]
HINGLISH_NO = ["cancel mat karo", "mat karo", "mat kar", "order mat karo", "rehne do", "rehne dijiye", "abhi nahi",
               "नहीं", "रुको", "मत करो", "रहने दो"]


@pytest.mark.parametrize("message", HINGLISH_YES)
def test_hinglish_and_hindi_yes(message):
    assert consent.classify(message) == consent.YES


@pytest.mark.parametrize("message", HINGLISH_NOT_YES)
def test_hinglish_that_is_not_a_yes(message):
    assert consent.classify(message) != consent.YES


@pytest.mark.parametrize("message", HINGLISH_NO)
def test_hinglish_and_hindi_no(message):
    assert consent.classify(message) == consent.NO


def test_a_yes_may_name_what_the_question_is_about():
    thali = frozenset({"veg", "thali", "coastal", "combo"})
    assert consent.classify("ye thali order kar do", thali) == consent.YES
    assert consent.classify("haan cancel kar do", frozenset({"cancel"})) == consent.YES
    assert consent.classify("ye thali nahi", thali) != consent.YES  # still never with "nahi"
    assert consent.classify("haan but thali kar do", thali) != consent.YES
    assert consent.classify("cancel mat karo", frozenset({"cancel"})) == consent.NO  # never a yes to a cancel
    assert consent.classify("haan mat", frozenset({"mat"})) != consent.YES  # "mat" can't be made a yes word


def test_hindi_words_are_whole_words():
    assert consent.words("हाँ, कर दो।") == ["हाँ", "कर", "दो"]
