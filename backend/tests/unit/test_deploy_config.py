"""The Vercel setup in the repo's top folder: one function (server.py) runs the same app, in Singapore,
long enough for the live order stream, with only the app's packages installed."""
import importlib.util
import json

from fastapi.testclient import TestClient

from app.core.settings import REPO_ROOT
from app.services.order_status import STREAM_SECONDS


def vercel():
    return json.loads((REPO_ROOT / "vercel.json").read_text(encoding="utf-8"))


def test_server_py_exposes_the_same_app_with_api_and_mcp_routes():
    spec = importlib.util.spec_from_file_location("vercel_server", REPO_ROOT / "server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert {"/api/health", "/api/chat", "/api/orders"} <= set(module.app.openapi()["paths"])
    assert "/mcp" in {getattr(r, "path", None) for r in module.app.routes}
    # An unknown API address is still the JSON 404, never the web page.
    r = TestClient(module.app).get("/api/no-such-thing")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_one_function_in_singapore_that_outlasts_the_order_stream():
    v = vercel()
    assert v["regions"] == ["sin1"]
    assert list(v["functions"]) == ["server.py"]
    fn = v["functions"]["server.py"]
    assert STREAM_SECONDS + 30 <= fn["maxDuration"] <= 300  # 300 s is the Hobby plan's limit
    assert fn["includeFiles"] == "frontend/dist/**"
    for kept_out in ("backend/tests/**", "backend/evals/**", "frontend/node_modules/**"):
        assert kept_out in fn["excludeFiles"]


def test_the_build_makes_the_page_and_the_live_install_has_no_test_tools():
    assert "npm run build --prefix frontend" in vercel()["buildCommand"]
    live = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "fastapi==" in live and "pytest" not in live
    local = (REPO_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    assert "-r ../requirements.txt" in local and "pytest==" in local
    assert (REPO_ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.12"
