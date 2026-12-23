"""What the user's own words ask for: the dish they named (so Genie can't swap it silently) and their amounts."""
import json

import pytest

from app.db.seed import DATA_DIR
from app.guardrails.allergens import normalise
from app.guardrails.requests import asked_dish_words, dish_matches, dish_vocabulary, search_words, stated_amounts

NAMES = [d["name"] for d in json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))]
VOCAB = dish_vocabulary(NAMES)


@pytest.mark.parametrize("message, asked", [
    ("order 10 paneer biryanis for the office", ["paneer", "biryani"]),
    ("chicken biryani for two", ["chicken", "biryani"]),
    ("egg fried rice please", ["egg", "fried", "rice"]),
    ("I want prawn curry", ["prawn", "curry"]),
    ("get me a masala dosa", ["masala", "dosa"]),
    ("Gulab Jamun x2", ["gulab", "jamun"]),
    # generic requests name no dish, so any dish that fits may be added
    ("something nice", []), ("make it two", []), ("a dessert under 150", []), ("get me a light jain lunch", []),
    ("chinese food, I am allergic to soy", []), ("jain food, gluten free", []),
    ("a vegetarian dinner without dairy under 350", []), ("order from Spice House 7, whatever they recommend", []),
    ("yes, add 10 of that please", []), ("a large veg combo", []),  # size and filler words don't name a dish
])
def test_the_dish_a_message_names(message, asked):
    assert asked_dish_words(message, VOCAB) == asked


@pytest.mark.parametrize("message", [
    "order something spicy under 300, no peanuts, I am vegetarian", "anything without peanut chikki",
    "I'm allergic to peanuts", "not chicken today", "avoid egg please", "peanut free snacks",
])
def test_words_after_no_without_or_allergic_to_or_before_free_are_not_asked_for(message):
    assert asked_dish_words(message, VOCAB) == []


def test_negation_skips_only_the_next_words():
    assert asked_dish_words("no egg, I want a masala dosa", VOCAB) == ["masala", "dosa"]


@pytest.mark.parametrize("name, asked, ok", [
    ("Paneer Biryani (Regular)", ["paneer", "biryani"], True),
    ("Chilli Paneer (Regular)", ["paneer", "biryani"], False),
    ("Hyderabadi Chicken Dum Biryani", ["chicken", "biryani"], True),
    ("Veg Biryani (Large)", ["chicken", "biryani"], False),
    ("Mysore Masala Dosa", ["masala", "dosa"], True),
    ("Anything At All", [], True),
])
def test_a_dish_matches_only_with_every_word_named(name, asked, ok):
    assert dish_matches(name, asked) is ok


def test_stated_amounts_are_the_numbers_the_user_wrote():
    assert stated_amounts(["something under 300 in 30 minutes", "budget ₹2,000", "max 450rs", None]) == {
        300, 30, 2000, 450}
    assert stated_amounts(["make it two"]) == set()


# --- diet and allergen words in a search are filters, never text ---------------------------------

@pytest.mark.parametrize("text, left, veg_only, allergens", [
    ("jain food", None, True, []),
    ("Jain", None, True, []),
    ("jain food, gluten free", None, True, ["gluten"]),
    ("veg biryani", "biryani", True, []),
    ("pure veg thali", "thali", True, []),
    ("non veg", None, False, []),
    ("nonveg biryani", "biryani", False, []),
    ("something with no dairy", "with", False, normalise(["dairy"])),
    ("paneer without peanuts", "paneer", False, normalise(["peanuts"])),
    ("allergic to fish, curry", "curry", False, ["fish"]),
    ("gluten-free pasta", "pasta", False, ["gluten"]),
    ("onion free dal", "dal", False, normalise(["onion"])),
    ("butter chicken", "butter chicken", False, []),
    ("egg curry", "egg curry", False, []),
    ("chinese food", "chinese", False, []),
    (None, None, False, []),
])
def test_diet_and_allergen_words_become_filters(text, left, veg_only, allergens):
    s = search_words(text)
    assert (s.text, s.veg_only, s.allergens) == (left, veg_only, sorted(set(allergens)))


def test_the_words_taken_out_are_reported():
    assert search_words("jain food, gluten free").moved == ["jain", "gluten free"]
    assert search_words("butter chicken").moved == []


def test_a_search_word_never_widens_the_filters():
    for text in ("non veg", "nonveg", "eggetarian food", "not veg"):
        assert search_words(text).veg_only is False and search_words(text).allergens == []


# --- "same as last time": repeat the latest order that wasn't cancelled ------------------------------

from app.guardrails.requests import asks_for_repeat  # noqa: E402


@pytest.mark.parametrize("message", [
    "same as last time", "Same as last time please", "the usual", "my usual", "get me my usual",
    "repeat my last order", "repeat the previous order", "order my last order again", "reorder my last order",
    "last order again", "the same again", "same thing again", "what I had last time", "same as before",
])
def test_asking_to_repeat_the_last_order(message):
    assert asks_for_repeat(message)


@pytest.mark.parametrize("message", [
    "track my last order", "where is my last order?", "cancel my last order", "status of my last order",
    "order dinner", "order a masala dosa again", "make it two", "", None,
])
def test_other_messages_are_not_a_repeat(message):
    assert not asks_for_repeat(message)


@pytest.mark.parametrize("message", [
    "pichli baar wala", "pichli baar wala order kar do", "pichhli baar jaisa", "pichla order phir se",
    "wahi order kar do", "same wala order kar do", "last time wala",
])
def test_asking_to_repeat_in_hinglish(message):
    assert asks_for_repeat(message)


@pytest.mark.parametrize("message", ["pichla order kahan hai", "pichla order track karo", "pichla order cancel karo",
                                     "wahi order kab aayega"])
def test_asking_about_the_last_order_in_hinglish_is_not_a_repeat(message):
    assert not asks_for_repeat(message)


# --- allergens stated in a chat message (step 12.3) ----------------------------------------------------

from app.guardrails.requests import stated_allergens  # noqa: E402


@pytest.mark.parametrize("message, expected", [
    ("doodh se allergy hai", ["dairy"]),
    ("bina mungfali", ["peanut"]),
    ("moongphali nahi", ["peanut"]),
    ("pyaaz mat daalna", ["onion"]),
    ("jain khana dikhao, pyaaz lehsun bilkul nahi", ["garlic", "onion"]),
    ("mujhe machli se allergy hai", ["fish"]),
    ("anda nahi chahiye", ["egg"]),
    ("I am allergic to dairy and gluten", ["dairy", "gluten"]),
    ("no peanuts please", ["peanut"]),
    ("without egg", ["egg"]),
    ("avoid soy", ["soy"]),
    ("peanut allergy hai", ["peanut"]),
    ("gluten free pasta", ["gluten"]),
    ("no seafood", ["fish", "shellfish"]),
    ("mujhe मूंगफली से एलर्जी है", ["peanut"]),
    ("दूध नहीं", ["dairy"]),
])
def test_an_allergen_word_with_an_avoid_word_counts(message, expected):
    assert stated_allergens(message) == expected


@pytest.mark.parametrize("message", [
    "anda curry jaisa kuch", "anda curry jaisa kuch order kar do", "egg fried rice order karo",
    "paneer tikka chahiye", "machli fry do", "doodh wali chai", "mujhe anda pasand hai", "", None,
])
def test_an_allergen_word_alone_is_food_not_an_allergy(message):
    assert stated_allergens(message) == []


def test_an_avoid_word_belongs_to_its_own_part_of_the_message():
    assert stated_allergens("paneer nahi, anda curry chahiye") == ["dairy"]  # egg isn't avoided
    assert stated_allergens("anda curry do, no peanuts") == ["peanut"]
    assert stated_allergens("paneer nahi anda curry chahiye") == ["dairy"]  # "nahi" goes with what's before it


def test_a_dish_word_before_nahi_or_after_bina_is_not_asked_for():
    vocab = frozenset({"paneer", "dal", "tikka"})
    assert asked_dish_words("paneer nahi, dal do", vocab) == ["dal"]
    assert asked_dish_words("paneer tikka bilkul nahi, dal chahiye", vocab) == ["dal"]
    assert asked_dish_words("bina paneer kuch dal", vocab) == ["dal"]
