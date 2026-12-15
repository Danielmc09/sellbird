"""An Apify token is checked when it is saved, not minutes later in a failed search."""

import httpx
import pytest

from sellbird import dashboard as dash
from tests.test_dashboard_signals import client  # noqa: F401  (fixture)


@pytest.fixture
def saved(monkeypatch):
    written = []
    monkeypatch.setattr(dash, "_write_env_file", lambda updates: written.append(dict(updates)))
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    return written


def _verdict(monkeypatch, value):
    async def fake(token):
        return value
    monkeypatch.setattr(dash, "_apify_token_status", fake)


def test_a_wrong_token_is_refused_and_not_saved(client, saved, monkeypatch):
    _verdict(monkeypatch, "bad")
    r = client.post("/api/settings/env", json={"APIFY_TOKEN": "apify_api_wrong"})
    assert r.status_code == 400 and "no aceptó" in r.json()["message"] and not saved


def test_a_good_token_is_saved(client, saved, monkeypatch):
    _verdict(monkeypatch, "ok")
    r = client.post("/api/settings/env", json={"APIFY_TOKEN": "apify_api_good", "NIMBLE_API_KEY": ""})
    assert r.json() == {"success": True} and saved[0]["APIFY_TOKEN"] == "apify_api_good"


def test_no_connection_saves_the_token_and_says_it_was_not_checked(client, saved, monkeypatch):
    _verdict(monkeypatch, "unreachable")
    r = client.post("/api/settings/env", json={"APIFY_TOKEN": "apify_api_x"}).json()
    assert r["success"] and "no pude comprobarlo" in r["warning"] and saved


def test_other_keys_are_not_checked_against_apify(client, saved, monkeypatch):
    async def boom(token):
        raise AssertionError("must not call Apify")
    monkeypatch.setattr(dash, "_apify_token_status", boom)
    assert client.post("/api/settings/env", json={"REOON_API_KEY": "k"}).json()["success"]


@pytest.mark.asyncio
async def test_the_check_reads_apifys_answer(monkeypatch):
    def answer(code):
        def handler(request):
            assert request.headers["authorization"] == "Bearer t" and request.url.host == "api.apify.com"
            return httpx.Response(code)
        return handler
    real = httpx.AsyncClient
    for code, want in ((200, "ok"), (401, "bad"), (500, "unreachable")):
        monkeypatch.setattr(httpx, "AsyncClient",
                            lambda **kw: real(transport=httpx.MockTransport(answer(code)), **kw))
        assert await dash._apify_token_status("t") == want

    def down(request):
        raise httpx.ConnectError("no network")
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(down), **kw))
    assert await dash._apify_token_status("t") == "unreachable"
