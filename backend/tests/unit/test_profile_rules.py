"""Single-field profile rules, without a database."""
import pytest

from app.core.errors import AppError
from app.services import profiles


@pytest.mark.parametrize("raw, expected", [
    ("Mumbai", "Mumbai"), (" mumbai ", "Mumbai"), ("Bangalore", "Bengaluru"), ("bengaluru", "Bengaluru"),
    ("DELHI", "Delhi"),
])
def test_city_matching(raw, expected):
    assert profiles.match_city(raw) == expected


@pytest.mark.parametrize("raw", ["Goa", "", None, "Mumbai City", 5])
def test_unknown_cities_are_refused(raw):
    with pytest.raises(AppError):
        profiles.match_city(raw)


@pytest.mark.parametrize("raw", ["veg", "Eggetarian", " jain ", "NONVEG"])
def test_diets(raw):
    assert profiles.check_diet(raw) == raw.strip().lower()


@pytest.mark.parametrize("raw", ["vegan", "", None, "non-veg", 1])
def test_unknown_diets_are_refused(raw):
    with pytest.raises(AppError):
        profiles.check_diet(raw)


def test_allergens_merge_aliases_and_keep_unknown_text():
    saved = profiles.check_allergens(["Peanuts", "PEANUT", "Kaju", "Sesame Seeds"])
    assert saved == ["peanut", "sesame seeds", "tree_nut"]
    assert profiles.unrecognised(saved) == ["sesame seeds"]


def test_allergens_must_be_a_list():
    for bad in (None, "peanut", {"a": 1}):
        with pytest.raises(AppError):
            profiles.check_allergens(bad)


def test_budget_rules():
    assert profiles.check_budget(None) is None
    assert profiles.check_budget(1) == 1
    for bad in (0, -1, True, 2.5, profiles.MAX_BUDGET + 1):
        with pytest.raises(AppError):
            profiles.check_budget(bad)
