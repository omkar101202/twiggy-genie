"""Genie's own calls to /mcp work whatever address the site runs on (a Vercel deployment or preview URL that
is not in MCP_ALLOWED_HOSTS), while outside clients on that address are still refused by the host check."""
import pytest

from app.core.settings import get_settings
from app.genie.mcp_client import INTERNAL_HOST
from tests.conftest import McpClient
from tests.integration.test_api_chat import of


@pytest.fixture
def only_the_live_domain(monkeypatch):
    """Like the live site: only its own domain is allowed, and the test client's host ("testserver") is not.
    Listed before `client` in a test, so the app is built with this setting."""
    monkeypatch.setattr(get_settings(), "mcp_allowed_hosts", "twiggy-genie.vercel.app")


def test_genie_works_on_a_site_address_missing_from_mcp_allowed_hosts(only_the_live_domain, genie, eval_token,
                                                                       chat_as):
    genie({"tools": [("search_restaurants", {"query": "paneer"}), ("view_cart", {})]}, {"text": "Here you go."})
    me = chat_as(eval_token())
    events = me.send("show me paneer dishes and my cart")
    assert [(r["name"], r["ok"]) for r in of(events, "tool_result")] == [("search_restaurants", True),
                                                                          ("view_cart", True)]
    assert of(events, "done") and not of(events, "error")


def test_an_outside_client_on_that_address_is_still_refused(only_the_live_domain, client, eval_token):
    assert McpClient(client, eval_token()).post("tools/list").status_code == 421
    r = McpClient(client, eval_token()).post("tools/list", headers={"Host": "twiggy-genie.vercel.app"})
    assert r.status_code == 200 and len(r.json()["result"]["tools"]) == 8


def test_behind_a_proxy_the_forwarded_live_domain_is_accepted(only_the_live_domain, client, eval_token):
    # Vercel: the function may see another Host; the domain the client used is in X-Forwarded-Host.
    r = McpClient(client, eval_token()).post("tools/list", headers={"X-Forwarded-Host": "twiggy-genie.vercel.app"})
    assert r.status_code == 200 and len(r.json()["result"]["tools"]) == 8


def test_a_forwarded_host_not_in_the_list_is_still_refused(only_the_live_domain, client, eval_token):
    assert McpClient(client, eval_token()).post("tools/list", headers={"X-Forwarded-Host": "evil.example"}
                                                ).status_code == 421


def test_a_forwarded_live_domain_without_a_valid_token_is_401(only_the_live_domain, client):
    r = McpClient(client, "twt_not_a_real_token").post("tools/list",
                                                       headers={"X-Forwarded-Host": "twiggy-genie.vercel.app"})
    assert r.status_code == 401


def test_the_internal_address_still_needs_a_valid_token(only_the_live_domain, client):
    r = McpClient(client, "twt_not_a_real_token").post("tools/list", headers={"Host": INTERNAL_HOST})
    assert r.status_code == 401
