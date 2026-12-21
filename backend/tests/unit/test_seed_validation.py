import copy

import pytest

from app.db.seed import SeedError, load_files, prepare


@pytest.fixture(scope="module")
def raw():
    return load_files()


def mutate(raw, kind, index, **changes):
    restaurants, dishes = copy.deepcopy(raw)
    target = restaurants if kind == "r" else dishes
    for k, v in changes.items():
        if v is KeyError:
            target[index].pop(k)
        else:
            target[index][k] = v
    return restaurants, dishes


def problems_for(*args):
    with pytest.raises(SeedError) as e:
        prepare(*args)
    return e.value.problems


def test_real_dataset_is_valid(raw):
    p = prepare(*raw)
    assert len(p.restaurants) == 120
    assert len(p.dishes) == 3000


def test_spice_level_zero_is_accepted(raw):
    p = prepare(*raw)
    assert sum(d["spice_level"] == 0 for d in p.dishes) == 430


def test_dataset_allergens_are_never_changed(raw):
    p = prepare(*raw)
    by_id = {d["id"]: d for d in p.dishes}
    for row in raw[1]:
        assert by_id[row["id"]]["allergens"] == row["allergens"]


def test_name_check_fills_only_inferred_allergens(raw):
    p = prepare(*raw)
    inferred = {d["id"]: d["inferred_allergens"] for d in p.dishes if d["inferred_allergens"]}
    names = {d["id"]: d["name"] for d in p.dishes}
    assert {tuple(v) for v in inferred.values()} == {("fish",), ("gluten",)}
    assert all(names[i].startswith("Fish Fry") for i, v in inferred.items() if v == ["fish"])
    assert all(names[i].startswith("Bhel Puri") for i, v in inferred.items() if v == ["gluten"])
    assert sum(v == ["fish"] for v in inferred.values()) == 93
    assert sum(v == ["gluten"] for v in inferred.values()) == 64


def test_descriptions_are_kept_only_as_raw_description(raw):
    p = prepare(*raw)
    for r in p.restaurants:
        assert "description" not in r
        assert isinstance(r["raw_description"], str)


def test_no_dataset_name_is_flagged(raw):
    p = prepare(*raw)
    assert not [r["id"] for r in p.restaurants if r["name_flagged"]]
    assert not [d["id"] for d in p.dishes if d["name_flagged"]]


def test_missing_allergens_field_means_unknown_not_error(raw):
    p = prepare(*mutate(raw, "d", 0, allergens=KeyError))
    d = next(d for d in p.dishes if d["id"] == "D0001")
    assert d["allergens_known"] is False
    assert d["allergens"] == []


@pytest.mark.parametrize("kind, index, changes, expected", [
    ("d", 0, {"spice_level": 6}, "D0001: spice_level 6"),
    ("d", 0, {"veg_type": "vegan"}, "D0001: veg_type 'vegan'"),
    ("d", 0, {"restaurant_id": "R999"}, "D0001: restaurant_id 'R999' does not exist"),
    ("d", 0, {"price": 0}, "D0001: price 0"),
    ("d", 0, {"price": 99.5}, "D0001: price 99.5"),
    ("d", 0, {"jain_friendly": "true"}, "D0001: jain_friendly must be true or false"),
    ("d", 0, {"allergens": ["peanut", ""]}, "D0001: allergens must be a list"),
    ("d", 0, {"name": ""}, "D0001: name must be non-empty"),
    ("r", 0, {"is_open": "false"}, "R001: is_open must be true or false"),
    ("r", 0, {"price_band": 5}, "R001: price_band 5"),
    ("r", 0, {"city": "Goa"}, "R001: city 'Goa'"),
    ("r", 0, {"lat": 123.0}, "R001: lat 123.0"),
    ("r", 0, {"open_hours": "all day"}, "R001: open_hours 'all day'"),
    ("r", 0, {"description": KeyError}, "R001: missing field(s) ['description']"),
])
def test_bad_rows_stop_the_seed_with_id_and_problem(raw, kind, index, changes, expected):
    problems = problems_for(*mutate(raw, kind, index, **changes))
    assert any(p.startswith(expected) for p in problems), problems


def test_duplicate_id_is_reported(raw):
    restaurants, dishes = copy.deepcopy(raw)
    dishes[1]["id"] = "D0001"
    problems = problems_for(restaurants, dishes)
    assert any(p.startswith("D0001: duplicate dish id") for p in problems)


def test_every_bad_row_is_reported_not_just_the_first(raw):
    restaurants, dishes = copy.deepcopy(raw)
    dishes[0]["spice_level"] = 9
    dishes[5]["price"] = -1
    problems = problems_for(restaurants, dishes)
    assert any(p.startswith("D0001:") for p in problems)
    assert any(p.startswith("D0006:") for p in problems)
