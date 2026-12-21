"""Refreshing a page address such as /login must return the app, while API and file 404s stay 404."""
from fastapi.testclient import TestClient

from app.main import create_app


def make_client(tmp_path):
    (tmp_path / "index.html").write_text("<div id='root'></div>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    return TestClient(create_app(frontend_dir=tmp_path))


def test_page_addresses_return_the_app(tmp_path):
    c = make_client(tmp_path)
    for path in ("/", "/login", "/signup", "/some/deeper/page"):
        r = c.get(path)
        assert r.status_code == 200, path
        assert "id='root'" in r.text


def test_real_files_are_served_and_missing_files_are_404(tmp_path):
    c = make_client(tmp_path)
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/assets/missing.js").status_code == 404


def test_unknown_api_address_is_a_json_404_not_the_page(tmp_path):
    r = make_client(tmp_path).get("/api/no-such-thing")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"
