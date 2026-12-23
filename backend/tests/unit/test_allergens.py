import pytest

from app.guardrails.allergens import infer_from_name, name_mentions, normalise


@pytest.mark.parametrize("raw, expected", [
    (["peanut"], ["peanut"]),
    (["Peanuts"], ["peanut"]),
    (["groundnut"], ["peanut"]),
    (["  Tree Nuts "], ["tree_nut"]),
    (["tree_nut"], ["tree_nut"]),
    (["cashew"], ["tree_nut"]),
    (["nuts"], ["peanut", "tree_nut"]),
    (["milk", "Dairy"], ["dairy"]),
    (["wheat"], ["gluten"]),
    (["soya"], ["soy"]),
    (["prawns"], ["shellfish"]),
    (["seafood"], ["fish", "shellfish"]),
    (["fish"], ["fish"]),
    (["eggs"], ["egg"]),
])
def test_aliases_map_to_canonical(raw, expected):
    assert normalise(raw) == expected


def test_unknown_allergen_text_is_kept_not_rejected():
    assert normalise(["Mushroom", "  sesame  seeds "]) == ["mushroom", "sesame seeds"]


def test_empty_terms_are_dropped():
    assert normalise(["", "   "]) == []


@pytest.mark.parametrize("name, expected", [
    ("Fish Fry (Large)", ["fish"]),
    ("Bhel Puri (Combo)", ["gluten"]),
    ("Paneer Butter Masala", ["dairy"]),
    ("Egg Fried Rice", ["egg"]),
    ("Prawn Curry", ["shellfish"]),
    ("Peanut Chikki", ["peanut"]),
    ("Idli Sambar", []),
    ("Butterfly Salad", []),  # whole words only: 'butterfly' is not 'butter'
])
def test_infer_from_name(name, expected):
    assert infer_from_name(name) == expected


def test_name_mentions_known_allergen_by_keyword():
    assert name_mentions("Fish Fry (Regular)", "fish")
    assert name_mentions("Kadai Paneer", "dairy")
    assert not name_mentions("Jeera Rice", "dairy")


def test_name_mentions_free_text_allergen_with_plural():
    assert name_mentions("Mushroom Masala", "mushroom")
    assert name_mentions("Stuffed Mushrooms", "mushroom")
    assert name_mentions("Sesame Seeds Ladoo", "sesame seeds")
    assert not name_mentions("Jeera Rice", "mushroom")


@pytest.mark.parametrize("raw, expected", [
    (["machli"], ["fish"]), (["machhi"], ["fish"]), (["doodh"], ["dairy"]), (["ande"], ["egg"]),
    (["jhinga"], ["shellfish"]), (["atta"], ["gluten"]), (["gehun"], ["gluten"]), (["mungfali"], ["peanut"]),
    (["moongfali"], ["peanut"]), (["akhrot"], ["tree_nut"]), (["मूंगफली"], ["peanut"]), (["दूध"], ["dairy"]),
    (["अंडा"], ["egg"]), (["मछली"], ["fish"]), (["pyaaz"], ["onion"]), (["lehsun"], ["garlic"]),
])
def test_hinglish_and_hindi_allergen_words(raw, expected):
    assert normalise(raw) == expected


def test_onion_and_garlic_block_dishes_that_name_them():
    from app.guardrails.allergens import blocking_allergens
    assert blocking_allergens("Pyaaz Kachori", [], [], True, ["pyaaz"]) == ["onion"]
    assert blocking_allergens("Onion Pakoda", [], [], True, ["onion"]) == ["onion"]
    assert blocking_allergens("Lemon Rice", [], [], True, ["pyaaz", "lehsun"]) == []
