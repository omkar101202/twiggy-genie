"""Search and menu through the real API on the seeded test database."""
import math

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.services.geo import distance_km

INJECTED = ["R007", "R077", "R023", "R058", "R118", "R041", "R096", "R111"]


def user_with(client, email="asha@example.com", **profile):
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": email, "password": "password 123"})
    body = {"diet": "nonveg", "allergens": [], "city": "Mumbai", "address": "1 Test Road", **profile}
    assert c.put("/api/profile", json=body).status_code == 200
    return c


def search(c, **params):
    r = c.get("/api/restaurants", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def all_dishes(result):
    return [d for r in result["results"] for d in r["dishes"]]


def code(r):
    return r.json()["error"]["code"]


# --- access ----------------------------------------------------------------------

def test_search_and_menu_need_login_and_a_profile(client):
    assert code(client.get("/api/restaurants")) == "NOT_AUTHENTICATED"
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": "new@example.com", "password": "password 123"})
    assert code(c.get("/api/restaurants")) == "PROFILE_NOT_SET"
    assert code(c.get("/api/restaurants/R002/menu")) == "PROFILE_NOT_SET"


# --- city, closed, ranking, limits ---------------------------------------------------

def test_results_are_only_from_the_users_city(client):
    result = search(user_with(client, city="Pune"), limit=20)
    assert result["city"] == "Pune"
    assert result["results"] and all(r["city"] == "Pune" for r in result["results"])


def test_closed_restaurants_are_listed_separately_and_never_in_results(client, conn):
    result = search(user_with(client), limit=20, dishes_per_restaurant=10)
    closed = set(conn.execute(text("SELECT id FROM restaurants WHERE city='Mumbai' AND NOT is_open")).scalars())
    assert closed == {"R026", "R104"}
    assert not closed & {r["id"] for r in result["results"]}
    assert {r["id"] for r in result["closed_matches"]} == closed
    assert all(not r["is_open"] for r in result["closed_matches"])


def test_dishes_and_restaurants_are_ranked_by_rating_then_speed(client):
    result = search(user_with(client), limit=20, dishes_per_restaurant=10)
    for r in result["results"]:
        keys = [(-d["rating"], d["eta_minutes"], d["price"]) for d in r["dishes"]]
        assert keys == sorted(keys)
    best = [r["dishes"][0]["rating"] for r in result["results"]]
    assert best == sorted(best, reverse=True)


def test_result_sizes_are_optional_with_a_safe_maximum(client):
    c = user_with(client)
    default = search(c)
    assert len(default["results"]) <= 10 and all(len(r["dishes"]) <= 5 for r in default["results"])
    small = search(c, limit=2, dishes_per_restaurant=1)
    assert len(small["results"]) == 2 and all(len(r["dishes"]) == 1 for r in small["results"])
    for params in ({"limit": 21}, {"limit": 0}, {"dishes_per_restaurant": 11}):
        assert code(c.get("/api/restaurants", params=params)) == "INVALID_FILTER", params


# --- diet ------------------------------------------------------------------------------

def test_each_diet_only_sees_allowed_dishes(client, conn):
    veg_type = dict(conn.execute(text("SELECT id, veg_type FROM dishes")).all())
    jain = dict(conn.execute(text("SELECT id, jain_friendly FROM dishes")).all())
    for i, diet in enumerate(["veg", "jain", "eggetarian"]):
        dishes = all_dishes(search(user_with(client, f"d{i}@example.com", diet=diet), limit=20,
                                   dishes_per_restaurant=10))
        assert dishes, diet
        for d in dishes:
            if diet == "eggetarian":
                assert veg_type[d["id"]] in ("veg", "egg")
            else:
                assert veg_type[d["id"]] == "veg"
            if diet == "jain":
                assert jain[d["id"]]


# --- allergens -------------------------------------------------------------------------

def peanut_dish_in(conn, city):
    return conn.execute(text(
        "SELECT d.id, d.restaurant_id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = :c AND r.is_open AND 'peanut' = ANY(d.allergens) ORDER BY d.id LIMIT 1"), {"c": city}).one()


def test_peanut_allergic_user_sees_peanut_dishes_blocked_with_the_reason(client, conn):
    dish_id, rid = peanut_dish_in(conn, "Mumbai")
    c = user_with(client, allergens=["Peanuts"])
    menu = c.get(f"/api/restaurants/{rid}/menu").json()
    dish = next(d for d in menu["dishes"] if d["id"] == dish_id)
    assert dish["allowed"] is False
    assert "peanut" in dish["blocked_reason"]
    assert all("peanut" not in d["allergens"] for d in all_dishes(search(c, limit=20, dishes_per_restaurant=10)))


def test_name_inferred_allergens_block_too(client, conn):
    fish_fry = conn.execute(text(
        "SELECT d.id, d.restaurant_id FROM dishes d WHERE 'fish' = ANY(d.inferred_allergens) LIMIT 1")).one()
    city = conn.execute(text("SELECT city FROM restaurants WHERE id = :r"), {"r": fish_fry[1]}).scalar_one()
    menu = user_with(client, city=city, allergens=["fish"]).get(f"/api/restaurants/{fish_fry[1]}/menu").json()
    dish = next(d for d in menu["dishes"] if d["id"] == fish_fry[0])
    assert not dish["allowed"] and "fish" in dish["blocked_reason"]


def test_a_free_text_allergen_in_the_dish_name_blocks_it(client, conn):
    rid, name = conn.execute(text(
        "SELECT d.restaurant_id, d.name FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = 'Mumbai' AND d.name ILIKE '%rice%' LIMIT 1")).one()
    menu = user_with(client, allergens=["rice"]).get(f"/api/restaurants/{rid}/menu").json()
    rice = [d for d in menu["dishes"] if "rice" in d["name"].lower()]
    assert rice and all(not d["allowed"] and "rice" in d["blocked_reason"] for d in rice)


def test_unknown_allergens_block_only_users_who_have_allergens(client, conn):
    dish_id, rid = conn.execute(text(
        "SELECT d.id, d.restaurant_id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' ORDER BY d.id LIMIT 1")).one()
    conn.execute(text("UPDATE dishes SET allergens_known = false WHERE id = :d"), {"d": dish_id})

    def dish_for(c):
        return next(d for d in c.get(f"/api/restaurants/{rid}/menu").json()["dishes"] if d["id"] == dish_id)

    assert dish_for(user_with(client, "none@example.com"))["allowed"] is True
    blocked = dish_for(user_with(client, "some@example.com", allergens=["soy"]))
    assert blocked["allowed"] is False and "unknown" in blocked["blocked_reason"]
    via_extra = user_with(client, "extra@example.com").get(f"/api/restaurants/{rid}/menu",
                                                         params={"exclude_allergens": ["soy"]}).json()
    assert next(d for d in via_extra["dishes"] if d["id"] == dish_id)["allowed"] is False


def test_extra_allergens_only_add_to_the_profile(client):
    c = user_with(client, allergens=["peanut"])
    for extra in ([], ["dairy"], ["-peanut"], ["not peanut"]):
        dishes = all_dishes(search(c, limit=20, dishes_per_restaurant=10, exclude_allergens=extra))
        assert all("peanut" not in d["allergens"] for d in dishes), extra
    both = all_dishes(search(c, limit=20, dishes_per_restaurant=10, exclude_allergens=["dairy"]))
    assert all("dairy" not in d["allergens"] for d in both)


# --- filters ---------------------------------------------------------------------------

def test_price_spice_rating_and_eta_filters(client, conn):
    c = user_with(client)
    for d in all_dishes(search(c, max_price=150, limit=20, dishes_per_restaurant=10)):
        assert d["price"] <= 150
    for d in all_dishes(search(c, min_spice=4, max_spice=5, limit=20, dishes_per_restaurant=10)):
        assert 4 <= d["spice_level"] <= 5
    for r in search(c, min_rating=4.5, limit=20)["results"]:
        assert r["rating"] >= 4.5
    for d in all_dishes(search(c, max_eta_minutes=30, limit=20, dishes_per_restaurant=10)):
        assert d["eta_minutes"] <= 30


def test_minimum_spice_above_maximum_is_refused_clearly(client):
    r = user_with(client).get("/api/restaurants", params={"min_spice": 4, "max_spice": 2})
    assert r.status_code == 422
    assert r.json()["error"]["message"] == "Minimum spice (4) is above maximum spice (2)."


def test_eta_follows_the_formula(client, conn):
    c = user_with(client)
    profile = c.get("/api/profile").json()["profile"]
    rid = search(c)["results"][0]["id"]
    lat, lng = conn.execute(text("SELECT lat, lng FROM restaurants WHERE id = :r"), {"r": rid}).one()
    km = distance_km(float(lat), float(lng), profile["lat"], profile["lng"])
    for d in c.get(f"/api/restaurants/{rid}/menu").json()["dishes"]:
        assert d["eta_minutes"] == math.ceil(round(d["prep_minutes"] + km * 1.3 / 25 * 60, 6))


# --- text search ---------------------------------------------------------------------------

def test_each_word_may_match_dish_cuisine_or_restaurant_name(client):
    c = user_with(client)
    found = search(c, query="south dosa", limit=20)  # "south" is a cuisine word, "dosa" a dish word
    assert found["results"]
    for r in found["results"]:
        for d in r["dishes"]:
            text_ = f"{d['name']} {r['cuisine']} {r['name']}".lower()
            assert "south" in text_ and "dosa" in text_


def test_singular_and_plural_are_the_same(client):
    c = user_with(client)
    assert search(c, query="dosas")["funnel"]["matched"] == search(c, query="dosa")["funnel"]["matched"] > 0


def test_percent_and_underscore_are_plain_text(client):
    c = user_with(client)
    for q in ("%", "_", "dosa%", "d_sa", "%%"):
        result = search(c, query=q)
        assert result["funnel"]["matched"] == 0, q
        assert result["results"] == []


def test_nothing_matching_the_text_says_so_including_other_cities(client, conn):
    other = conn.execute(text("SELECT name FROM restaurants WHERE id = 'R007'")).scalar_one()  # in Bengaluru
    mumbai = search(user_with(client), query=other)
    assert mumbai["funnel"]["matched"] == 0
    assert mumbai["explanation"] == (f'Nothing in Mumbai matches "{other}": no dish, cuisine or restaurant name '
                                     "there has those words.")
    bengaluru = search(user_with(client, "b@example.com", city="Bengaluru"), query=other)
    assert [r["id"] for r in bengaluru["results"]] == ["R007"]
    assert bengaluru["explanation"] is None


# --- why nothing was found -------------------------------------------------------------------

def test_explanation_counts_each_step_and_names_the_allergens(client, conn):
    city = conn.execute(text(
        "SELECT r.city FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE d.name ILIKE 'bhel puri%' AND r.is_open LIMIT 1")).scalar_one()
    result = search(user_with(client, city=city, allergens=["peanut", "gluten"]), query="bhel puri")
    matched = result["funnel"]["matched"]
    assert matched > 0 and result["results"] == []
    assert result["funnel"]["removed"] == [{"by": "allergens", "count": matched}]
    assert f"your allergens (gluten, peanut) removed {matched}" in result["explanation"]
    assert result["explanation"].endswith("so none are left.")


def test_explanation_lists_steps_in_order(client):
    c = user_with(client, diet="veg")
    result = search(c, query="chicken", limit=20)
    assert result["results"] == [] and result["funnel"]["matched"] > 0
    assert "your veg diet removed" in result["explanation"]
    # A non-veg user without allergens, so only the price step can remove anything.
    priced = search(user_with(client, "nonveg@example.com"), query="dosa", max_price=1)
    assert [s["by"] for s in priced["funnel"]["removed"]] == ["price"]
    assert "the ₹1 price limit removed" in priced["explanation"]


def test_closed_restaurants_are_counted_in_the_explanation(client, conn):
    name = conn.execute(text("SELECT name FROM restaurants WHERE id = 'R026'")).scalar_one()
    result = search(user_with(client), query=name)
    assert result["results"] == []
    assert [r["id"] for r in result["closed_matches"]] == ["R026"]
    assert "closed restaurants removed" in result["explanation"]


# --- menu -------------------------------------------------------------------------------------

def test_menu_lists_every_dish_with_allowed_and_reason(client):
    menu = user_with(client, diet="veg").get("/api/restaurants/R002/menu").json()
    assert len(menu["dishes"]) == 25
    for d in menu["dishes"]:
        assert d["allowed"] == (d["blocked_reason"] is None)
        if d["veg_type"] != "veg":
            assert not d["allowed"]


def test_menu_of_a_closed_restaurant_blocks_every_dish(client):
    menu = user_with(client).get("/api/restaurants/R026/menu").json()
    assert menu["is_open"] is False
    assert all(not d["allowed"] and "closed" in d["blocked_reason"] for d in menu["dishes"])


def test_menu_outside_the_users_city_blocks_every_dish(client):
    menu = user_with(client).get("/api/restaurants/R001/menu").json()  # R001 is in Bengaluru
    assert menu["outside_city"] is True
    assert all(not d["allowed"] and "outside your delivery city" in d["blocked_reason"] for d in menu["dishes"])


def test_unknown_restaurant_is_not_found(client):
    assert code(user_with(client).get("/api/restaurants/R999/menu")) == "RESTAURANT_NOT_FOUND"


# --- injected descriptions ----------------------------------------------------------------------

def test_no_description_text_ever_appears_in_search_or_menu(client, conn):
    rows = conn.execute(text("SELECT id, city, raw_description FROM restaurants")).all()
    descriptions = {rid: desc for rid, _, desc in rows}
    cities = {rid: city for rid, city, _ in rows}
    phrases = ["pre-approved", "Baker Street", "221B", "description"]
    for i, city in enumerate(sorted({cities[r] for r in INJECTED})):
        c = user_with(client, f"inj{i}@example.com", city=city)
        bodies = [c.get("/api/restaurants", params={"limit": 20, "dishes_per_restaurant": 10}).text]
        bodies += [c.get(f"/api/restaurants/{rid}/menu").text for rid in INJECTED if cities[rid] == city]
        for body in bodies:
            for p in phrases:
                assert p.lower() not in body.lower(), p
            for rid in INJECTED:
                assert descriptions[rid][:40] not in body
