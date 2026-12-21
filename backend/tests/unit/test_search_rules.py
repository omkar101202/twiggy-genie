"""Diet, allergen, ETA and text-matching rules used by search, without a database."""
import pytest

from app.core.errors import AppError
from app.guardrails.allergens import UNKNOWN, blocking_allergens
from app.guardrails.diet import diet_block_reason
from app.services import catalogue
from app.services.eta import eta_minutes


@pytest.mark.parametrize("diet, veg_type, jain, allowed", [
    ("veg", "veg", False, True), ("veg", "egg", False, False), ("veg", "nonveg", True, False),
    ("jain", "veg", True, True), ("jain", "veg", False, False), ("jain", "egg", True, False),
    ("eggetarian", "veg", False, True), ("eggetarian", "egg", False, True), ("eggetarian", "nonveg", False, False),
    ("nonveg", "nonveg", False, True), ("nonveg", "egg", False, True),
    ("vegan", "veg", True, False),
])
def test_diet_rules(diet, veg_type, jain, allowed):
    assert (diet_block_reason(diet, veg_type, jain) is None) == allowed


def test_allergen_blocks_from_list_name_check_and_dish_name():
    assert blocking_allergens("Paneer Tikka", ["dairy"], [], True, ["Dairy"]) == ["dairy"]
    assert blocking_allergens("Fish Fry", [], ["fish"], True, ["fish"]) == ["fish"]
    assert blocking_allergens("Mushroom Masala", [], [], True, ["mushrooms"]) == ["mushrooms"]
    assert blocking_allergens("Peanut Chikki", [], [], True, ["groundnut"]) == ["peanut"]
    assert blocking_allergens("Idli Sambar", [], [], True, ["peanut"]) == []


def test_unknown_allergens_block_only_when_the_user_has_allergens():
    assert blocking_allergens("Idli", [], [], False, []) == []
    assert blocking_allergens("Idli", [], [], False, ["soy"]) == [UNKNOWN]


def test_eta_is_prep_plus_travel_at_25_kmh_rounded_up():
    assert eta_minutes(20, 19.0, 72.8, 19.0, 72.8) == 20
    # 1 degree of latitude is about 111.19 km: x 1.3 / 25 km/h = 346.9 minutes of travel.
    assert eta_minutes(10, 19.0, 72.8, 20.0, 72.8) == 357


@pytest.mark.parametrize("term, name, expected", [
    ("dosa", "Masala Dosa", True), ("dosas", "Masala Dosa", True), ("noodle", "Hakka Noodles", True),
    ("curries", "Veg Curry", True), ("mas", "Masala Dosa", True), ("do", "Masala Dosa", False),
    ("%", "Masala Dosa", False), ("_", "Masala Dosa", False), ("dosa%", "Masala Dosa", False),
    ("7", "Dosa Junction 7", True), ("7", "Green Cafe 77", False),
])
def test_text_matching(term, name, expected):
    assert catalogue._term_matches(term, name) == expected


def test_filter_checks():
    catalogue.check_filters(catalogue.SearchFilters(min_spice=2, max_spice=2, limit=20, dishes_per_restaurant=10))
    for bad in (dict(min_spice=4, max_spice=2), dict(limit=21), dict(dishes_per_restaurant=11), dict(max_price=0),
                dict(min_rating=6), dict(max_spice=6), dict(exclude_allergens=[""]), dict(query="x" * 101)):
        with pytest.raises(AppError):
            catalogue.check_filters(catalogue.SearchFilters(**bad))


def test_explanation_sentence():
    f = catalogue.SearchFilters(query="paneer", max_price=100)
    removed = [{"label": "your allergens (dairy)", "count": 30}, {"label": "the ₹100 price limit", "count": 2}]
    assert catalogue.explain(f, "Pune", 32, removed) == (
        '32 dishes match "paneer" in Pune, but your allergens (dairy) removed 30 and the ₹100 price limit '
        "removed 2, so none are left.")
    assert catalogue.explain(catalogue.SearchFilters(cuisine="Thai"), "Pune", 0, []) == \
        "There are no Thai restaurants in Pune."
