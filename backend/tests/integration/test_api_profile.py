"""Profile rules through the real API on the test database."""
from fastapi.testclient import TestClient
from sqlalchemy import text

GOOD = {"diet": "veg", "allergens": ["peanut"], "city": "Mumbai", "address": "12 Marine Drive"}


def new_user(client, email="asha@example.com"):
    c = TestClient(client.app)
    assert c.post("/api/auth/signup", json={"email": email, "password": "password 123"}).status_code == 201
    return c


def put(c, **changes):
    body = {**GOOD, **changes}
    return c.put("/api/profile", json={k: v for k, v in body.items() if v is not ...})


def code(r):
    return r.json()["error"]["code"]


def centre(conn, city):
    lat, lng = conn.execute(text("SELECT round(avg(lat), 5), round(avg(lng), 5) FROM restaurants WHERE city = :c"),
                            {"c": city}).one()
    return float(lat), float(lng)


def profile_rows(conn):
    return conn.execute(text("SELECT count(*) FROM profiles")).scalar_one()


# --- reading -------------------------------------------------------------------

def test_profile_needs_login(client):
    assert code(client.get("/api/profile")) == "NOT_AUTHENTICATED"
    assert code(client.put("/api/profile", json=GOOD)) == "NOT_AUTHENTICATED"


def test_profile_not_set_yet(client):
    r = new_user(client).get("/api/profile")
    assert r.status_code == 404
    assert code(r) == "PROFILE_NOT_SET"


def test_options_list_diets_cities_and_common_allergens(client):
    o = client.get("/api/profile/options").json()
    assert [d["value"] for d in o["diets"]] == ["veg", "eggetarian", "jain", "nonveg"]
    assert o["cities"] == ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
    assert {a["value"] for a in o["allergens"]} == {"dairy", "egg", "fish", "gluten", "peanut", "shellfish",
                                                      "soy", "tree_nut"}


# --- saving and reading back ---------------------------------------------------

def test_save_then_read_back_after_logging_in_again(client):
    c = new_user(client)
    assert put(c, budget=400).status_code == 200
    c.post("/api/auth/logout")
    c.post("/api/auth/login", json={"email": "asha@example.com", "password": "password 123"})
    p = c.get("/api/profile").json()["profile"]
    assert (p["diet"], p["allergens"], p["city"], p["address"], p["budget"]) == (
        "veg", ["peanut"], "Mumbai", "12 Marine Drive", 400)


def test_saving_again_replaces_the_whole_profile(client):
    c = new_user(client)
    put(c, budget=400)
    p = put(c, diet="nonveg", allergens=[], city="Pune", address="FC Road").json()["profile"]
    assert (p["diet"], p["allergens"], p["city"], p["budget"]) == ("nonveg", [], "Pune", None)


# --- required fields -----------------------------------------------------------

def test_each_required_field_must_be_sent(client, conn):
    c = new_user(client)
    for missing in ("diet", "allergens", "city", "address"):
        r = put(c, **{missing: ...})
        assert r.status_code == 422, missing
        assert code(r) == "PROFILE_FIELDS_MISSING"
        assert missing in r.json()["error"]["message"]
    assert profile_rows(conn) == 0


def test_a_refused_save_changes_nothing(client):
    c = new_user(client)
    put(c, budget=400)
    assert put(c, diet="vegan", city="Pune").status_code == 422
    assert put(c, address=...).status_code == 422
    p = c.get("/api/profile").json()["profile"]
    assert (p["diet"], p["city"], p["budget"]) == ("veg", "Mumbai", 400)


def test_empty_allergens_only_when_sent_on_purpose(client):
    c = new_user(client)
    assert put(c, allergens=[]).json()["profile"]["allergens"] == []
    assert code(put(c, allergens=None)) == "PROFILE_FIELDS_MISSING"
    assert code(put(c, allergens=...)) == "PROFILE_FIELDS_MISSING"


def test_unknown_fields_are_refused(client):
    assert code(put(new_user(client), password_hash="x")) == "INVALID_INPUT"


# --- diet and city -------------------------------------------------------------

def test_unknown_diet_is_refused(client):
    for bad in ("vegan", "", "VEG GAN"):
        r = put(new_user(client, f"d{len(bad)}@example.com"), diet=bad)
        assert code(r) in ("INVALID_PROFILE", "PROFILE_FIELDS_MISSING"), bad
    assert put(new_user(client, "ok@example.com"), diet=" Jain ").json()["profile"]["diet"] == "jain"


def test_unknown_city_is_refused(client):
    r = put(new_user(client), city="Goa")
    assert r.status_code == 422
    assert code(r) == "INVALID_PROFILE"
    assert "Bengaluru" in r.json()["error"]["message"]


def test_city_names_are_matched_loosely(client):
    c = new_user(client)
    assert put(c, city="  mumbai ").json()["profile"]["city"] == "Mumbai"
    assert put(c, city="Bangalore").json()["profile"]["city"] == "Bengaluru"
    assert put(c, city="BANGALORE").json()["profile"]["city"] == "Bengaluru"


# --- allergens -----------------------------------------------------------------

def test_allergens_are_normalised_and_unknown_ones_are_kept_and_reported(client):
    p = put(new_user(client), allergens=["Peanuts", " groundnut ", "Mushroom", "nuts"]).json()["profile"]
    assert p["allergens"] == ["mushroom", "peanut", "tree_nut"]
    assert p["unrecognised_allergens"] == ["mushroom"]


def test_allergen_limits(client):
    c = new_user(client)
    assert code(put(c, allergens=[f"thing{i}" for i in range(21)])) == "INVALID_PROFILE"
    assert code(put(c, allergens=["x" * 41])) == "INVALID_PROFILE"
    assert code(put(c, allergens=["  "])) == "INVALID_PROFILE"
    assert put(c, allergens=[f"thing{i}" for i in range(20)]).status_code == 200


# --- address and budget --------------------------------------------------------

def test_address_is_required_cleaned_and_limited(client):
    c = new_user(client)
    assert code(put(c, address="   ")) == "INVALID_PROFILE"
    assert code(put(c, address="x" * 201)) == "INVALID_PROFILE"
    assert put(c, address="Flat 4\u200b,\x07  Bandra").json()["profile"]["address"] == "Flat 4, Bandra"


def test_budget_is_optional_and_must_be_positive_whole_rupees(client):
    c = new_user(client)
    assert put(c).json()["profile"]["budget"] is None
    assert put(c, budget=500).json()["profile"]["budget"] == 500
    for bad in (0, -5, 100_001):
        assert code(put(c, budget=bad)) == "INVALID_PROFILE", bad
    for bad in (True, 12.5, "500"):
        assert code(put(c, budget=bad)) == "INVALID_INPUT", bad


# --- location ------------------------------------------------------------------

def test_default_location_is_the_city_centre(client, conn):
    p = put(new_user(client)).json()["profile"]
    assert (p["lat"], p["lng"]) == centre(conn, "Mumbai")
    assert p["location"] == "city_centre"


def test_nearby_device_location_is_kept(client, conn):
    lat, lng = centre(conn, "Mumbai")
    r = put(new_user(client), lat=lat + 0.05, lng=lng - 0.03).json()
    assert (r["profile"]["lat"], r["profile"]["lng"]) == (round(lat + 0.05, 5), round(lng - 0.03, 5))
    assert r["profile"]["location"] == "my_location"
    assert r["notices"] == []


def test_far_away_location_falls_back_to_the_city_centre_with_a_notice(client, conn):
    r = put(new_user(client), lat=28.61, lng=77.21).json()  # Delhi coordinates for a Mumbai profile
    assert (r["profile"]["lat"], r["profile"]["lng"]) == centre(conn, "Mumbai")
    assert r["profile"]["location"] == "city_centre"
    assert "city centre" in r["notices"][0]


def test_changing_city_moves_the_location_to_the_new_centre(client, conn):
    c = new_user(client)
    lat, lng = centre(conn, "Mumbai")
    put(c, lat=lat + 0.05, lng=lng)
    moved = put(c, city="Pune").json()
    assert (moved["profile"]["lat"], moved["profile"]["lng"]) == centre(conn, "Pune")
    # Even if the old Mumbai coordinates are sent again with the new city, they are too far away.
    resent = put(c, city="Pune", lat=lat + 0.05, lng=lng).json()
    assert (resent["profile"]["lat"], resent["profile"]["lng"]) == centre(conn, "Pune")
    assert resent["notices"]


def test_location_needs_both_coordinates_as_numbers(client):
    c = new_user(client)
    assert code(put(c, lat=19.0)) == "INVALID_PROFILE"
    assert code(put(c, lat=200, lng=72.8)) == "INVALID_PROFILE"
    assert code(put(c, lat="19.0", lng="72.8")) == "INVALID_INPUT"


# --- isolation -----------------------------------------------------------------

def test_one_user_never_sees_another_users_profile(client):
    a = new_user(client, "a@example.com")
    b = new_user(client, "b@example.com")
    put(a, address="A's secret address")
    r = b.get("/api/profile")
    assert code(r) == "PROFILE_NOT_SET"
    assert "secret" not in r.text
    put(b, city="Delhi", address="B's flat")
    assert a.get("/api/profile").json()["profile"]["address"] == "A's secret address"
