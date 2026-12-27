"""/mcp behind Vercel's proxy: the public address may arrive in X-Forwarded-Host or with a port. Only an
address in MCP_ALLOWED_HOSTS is ever passed on; anything else is left for the SDK to refuse (421)."""
import pytest

from app.mcp_server.auth import public_host

LIVE = ["twiggy-genie-phi-gold.vercel.app"]


def scope(**headers) -> dict:
    return {"type": "http", "headers": [(k.replace("_", "-").encode(), v.encode()) for k, v in headers.items()]}


@pytest.mark.parametrize("headers, expected", [
    ({"host": "twiggy-genie-phi-gold.vercel.app"}, "twiggy-genie-phi-gold.vercel.app"),
    ({"host": "TWIGGY-GENIE-PHI-GOLD.vercel.app"}, "TWIGGY-GENIE-PHI-GOLD.vercel.app"),
    ({"host": "twiggy-genie-phi-gold.vercel.app:443"}, "twiggy-genie-phi-gold.vercel.app:443"),
    # Vercel: the function sees another host, the public one is forwarded
    ({"host": "twiggy-genie-abc123-omkar.vercel.app", "x_forwarded_host": "twiggy-genie-phi-gold.vercel.app"},
     "twiggy-genie-phi-gold.vercel.app"),
    ({"host": "localhost", "x_forwarded_host": "twiggy-genie-phi-gold.vercel.app, proxy.internal"},
     "twiggy-genie-phi-gold.vercel.app"),
    ({"host": "127.0.0.1:8000", "x_forwarded_host": "twiggy-genie-phi-gold.vercel.app:443"},
     "twiggy-genie-phi-gold.vercel.app:443"),
])
def test_the_allowed_public_address_is_found(headers, expected):
    assert public_host(scope(**headers), LIVE) == expected


@pytest.mark.parametrize("headers", [
    {"host": "evil.example"},
    {"host": "evil.example", "x_forwarded_host": "also-evil.example"},
    {"host": "twiggy-genie-phi-gold.vercel.app.evil.example"},
    {"host": "twiggy-genie-phi-gold.vercel.app:abc"},
    {},
])
def test_an_address_not_in_the_list_is_never_passed_on(headers):
    assert public_host(scope(**headers), LIVE) is None


@pytest.mark.parametrize("host", ["twiggy-genie-abc123-omkar.vercel.app", "twiggy-genie-abc123-omkar.vercel.app:443"])
def test_vercel_deployment_addresses_are_allowed(host):
    assert public_host(scope(host=host), LIVE) == host


@pytest.mark.parametrize("host", ["vercel.app", "evilvercel.app", "x.vercel.app.evil.example", "x.vercel.application"])
def test_only_real_vercel_app_names_count(host):
    assert public_host(scope(host=host), ["localhost:*"]) is None


@pytest.mark.parametrize("entry", ["https://twiggy-genie-phi-gold.vercel.app", "https://twiggy-genie-phi-gold.vercel.app/",
                                   " Twiggy-Genie-Phi-Gold.vercel.app ", '"twiggy-genie-phi-gold.vercel.app"'])
def test_an_allowed_host_written_with_https_or_a_slash_still_matches(entry):
    assert public_host(scope(host="twiggy-genie-phi-gold.vercel.app"), [entry]) is not None


def test_any_port_entries_still_work_locally():
    assert public_host(scope(host="localhost:8000"), ["localhost:*", "127.0.0.1:*"]) == "localhost:8000"
    assert public_host(scope(host="localhost:8000"), ["127.0.0.1:*"]) is None
