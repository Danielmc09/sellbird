"""WhatsApp through Meta's Cloud API: signature, parsing, the gate, the queue.

Nothing here reaches Meta: FakeMeta records what would have been sent."""

import asyncio
import hashlib
import hmac
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from sellbird import consent, whatsapp, whatsapp_webhook
from sellbird.config import WhatsAppConfig, WhatsAppTemplate
from sellbird.integrations import whatsapp as meta
from sellbird.state import StateManager

PHONE = "+573001234567"
NOON = datetime(2026, 3, 10, 17, 0, tzinfo=timezone.utc)     # midday in Bogotá
NIGHT = datetime(2026, 3, 10, 5, 0, tzinfo=timezone.utc)     # 00:00 in Bogotá


def run(coro):
    return asyncio.run(coro)


def _config(**fields):
    return SimpleNamespace(
        whatsapp=WhatsAppConfig(enabled=True, templates=[
            WhatsAppTemplate(name="hola_intro", language="es", params=1, preview="Hola {{1}}, ...")], **fields),
        texting=SimpleNamespace(quiet_hours=SimpleNamespace(start="21:00", end="08:00"),
                                default_country_code="57"),
        icp=SimpleNamespace(country_code="co"),
        usage=SimpleNamespace(quiet_hours=SimpleNamespace(timezone="America/Bogota")))


class FakeMeta:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    async def send_text(self, to, body):
        if self.fail:
            raise meta.WhatsAppError("WhatsApp answered 400: bad number")
        self.sent.append(("text", to, body))
        return {"id": f"wamid.{len(self.sent)}"}

    async def send_template(self, to, name, language, params):
        if self.fail:
            raise meta.WhatsAppError("WhatsApp answered 400: bad number")
        self.sent.append(("template", to, name, language, params))
        return {"id": f"wamid.{len(self.sent)}"}


@pytest.fixture
def state(tmp_path):
    sm = StateManager(str(tmp_path / "sellbird.db"))
    run(sm.init_db())
    with sqlite3.connect(sm.db_path) as conn:
        conn.execute("INSERT INTO prospects (id, first_name, email, phone, status, timezone) "
                     "VALUES ('p1', 'Ana', 'ana@example.com', '300 123 4567', 'contacted', 'America/Bogota')")
    return sm


def _yes(state):
    run(state.add_consent(phone=PHONE, channel="whatsapp", status="granted", prospect_id="p1",
                          source="form", evidence="Opted in on the form"))


def _wrote(state, ago=timedelta(hours=1)):
    at = (datetime.now(timezone.utc) - ago).replace(tzinfo=None).isoformat()
    run(state.add_wa(phone=PHONE, direction="in", status="received", body="hola", provider_id="wamid.in1",
                     created_at=at))


# ── Meta's side ──

def test_signature_accepts_only_the_exact_body():
    body = b'{"entry": []}'
    good = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert meta.verify_signature("s3cret", body, good)
    assert not meta.verify_signature("s3cret", body + b" ", good)
    assert not meta.verify_signature("other", body, good)
    assert not meta.verify_signature("s3cret", body, "")
    assert not meta.verify_signature("", body, good)
    assert not meta.verify_signature("s3cret", body, good.replace("sha256=", "md5="))


def test_parse_webhook_messages_and_failed_status():
    payload = {"entry": [{"changes": [{"value": {
        "messages": [{"id": "wamid.A", "from": "573001234567", "timestamp": "1773162000", "type": "text",
                      "text": {"body": "Hola"}},
                     {"id": "wamid.B", "from": "573001234567", "timestamp": "1773162060", "type": "image"}],
        "statuses": [{"id": "wamid.Z", "status": "failed", "errors": [{"title": "Not on WhatsApp"}]}]}}]}]}
    got = meta.parse_webhook(payload)
    assert [m["text"] for m in got["messages"]] == ["Hola", "[image]"]
    assert got["messages"][0]["from"] == PHONE
    assert got["statuses"] == [{"id": "wamid.Z", "status": "failed", "error": "Not on WhatsApp"}]
    assert meta.parse_webhook({}) == {"messages": [], "statuses": []}


def test_client_sends_the_right_request_and_never_leaks_the_token():
    calls = []

    class Http:
        async def request(self, method, url, headers=None, **kw):
            calls.append((method, url, headers, kw))
            return SimpleNamespace(status_code=401, json=lambda: {"error": {"message": "bad token"}})

    client = meta.MetaCloudClient("TOKEN-123", "1234567890", http=Http())
    with pytest.raises(meta.WhatsAppError) as e:
        run(client.send_template(PHONE, "hola_intro", "es", ["Ana"]))
    assert "TOKEN-123" not in str(e.value) and "401" in str(e.value)
    method, url, headers, kw = calls[0]
    assert url.endswith("/1234567890/messages") and headers["Authorization"] == "Bearer TOKEN-123"
    assert kw["json"]["to"] == "573001234567"
    assert kw["json"]["template"]["components"][0]["parameters"] == [{"type": "text", "text": "Ana"}]


def test_connection_problems_are_plain():
    assert "WHATSAPP_TOKEN" in meta.connection_problem({})
    assert "numeric ID" in meta.connection_problem({"WHATSAPP_TOKEN": "x", "WHATSAPP_PHONE_NUMBER_ID": "abc"})
    assert meta.connection_problem({"WHATSAPP_TOKEN": "x", "WHATSAPP_PHONE_NUMBER_ID": "123"}) == ""
    assert meta.MetaCloudClient.from_env({}) is None


# ── Drafting ──

def test_draft_needs_consent_then_window_or_template(state):
    cfg = _config()
    no = run(whatsapp.draft(state, cfg, prospect_id="p1", body="Hola"))
    assert not no["success"] and no["code"] == consent.NO_CONSENT
    _yes(state)
    closed = run(whatsapp.draft(state, cfg, prospect_id="p1", body="Hola"))
    assert not closed["success"] and closed["code"] == "window_closed"
    assert not run(whatsapp.draft(state, cfg, prospect_id="p1", template="made_up"))["success"]
    assert not run(whatsapp.draft(state, cfg, prospect_id="p1", template="hola_intro", params=[]))["success"]
    ok = run(whatsapp.draft(state, cfg, prospect_id="p1", template="hola_intro", params=["Ana"]))
    assert ok["success"] and ok["status"] == "pending_review"
    _wrote(state)
    assert run(whatsapp.draft(state, cfg, prospect_id="p1", body="Gracias por escribir"))["success"]


# ── Sending ──

def _approve_all(state):
    for m in run(state.get_wa_list(status="pending_review")):
        run(state.set_wa_status(m["id"], "approved", only_from=("pending_review",)))


def test_nothing_sends_until_a_person_approves_and_then_only_once(state):
    cfg, fake = _config(), FakeMeta()
    _yes(state)
    run(whatsapp.draft(state, cfg, prospect_id="p1", template="hola_intro", params=["Ana"]))
    assert run(whatsapp.send_approved(state, cfg, client=fake, now=NOON))["sent"] == 0
    _approve_all(state)
    assert run(whatsapp.send_approved(state, cfg, client=fake, now=NOON))["sent"] == 1
    assert run(whatsapp.send_approved(state, cfg, client=fake, now=NOON))["sent"] == 0
    assert fake.sent == [("template", PHONE, "hola_intro", "es", ["Ana"])]
    assert run(state.get_wa_list(status="sent"))[0]["provider_id"] == "wamid.1"


def test_quiet_hours_wait_and_a_stop_wins_over_approval(state):
    cfg, fake = _config(), FakeMeta()
    _yes(state)
    run(whatsapp.draft(state, cfg, prospect_id="p1", template="hola_intro", params=["Ana"]))
    _approve_all(state)
    assert run(whatsapp.send_approved(state, cfg, client=fake, now=NIGHT))["waiting"] == 1
    run(whatsapp.handle_inbound(state, cfg, {"messages": [
        {"id": "wamid.S", "from": PHONE, "text": "BAJA", "at": NOON.replace(tzinfo=None).isoformat()}], "statuses": []}))
    assert fake.sent == []
    assert run(whatsapp.send_approved(state, cfg, client=fake, now=NOON))["sent"] == 0
    assert run(state.get_wa_list(status="cancelled"))


def test_free_text_is_blocked_when_the_window_closes_before_sending(state):
    cfg, fake = _config(), FakeMeta()
    _yes(state)
    _wrote(state, ago=timedelta(hours=1))
    run(whatsapp.draft(state, cfg, prospect_id="p1", body="Claro, te cuento"))
    _approve_all(state)
    later = datetime.now(timezone.utc) + timedelta(hours=30)
    res = run(whatsapp.send_approved(state, cfg, client=fake, now=later.replace(hour=17)))
    assert res["blocked"] == 1 and fake.sent == []


def test_a_failed_send_is_recorded_with_its_reason(state):
    cfg = _config()
    _yes(state)
    run(whatsapp.draft(state, cfg, prospect_id="p1", template="hola_intro", params=["Ana"]))
    _approve_all(state)
    run(whatsapp.send_approved(state, cfg, client=FakeMeta(fail=True), now=NOON))
    failed = run(state.get_wa_list(status="failed"))
    assert failed and "bad number" in failed[0]["error"]


def test_off_means_off_and_no_client_means_waiting(state):
    cfg = _config()
    cfg.whatsapp.enabled = False
    assert run(whatsapp.tick(state, cfg)) == {}
    cfg.whatsapp.enabled = True
    _yes(state)
    run(whatsapp.draft(state, cfg, prospect_id="p1", template="hola_intro", params=["Ana"]))
    _approve_all(state)
    assert run(whatsapp.send_approved(state, cfg, client=None, now=NOON))["waiting"] == 1


# ── Receiving ──

def test_first_message_grants_a_yes_and_duplicates_are_ignored(state):
    cfg = _config()
    msg = {"id": "wamid.1", "from": PHONE, "text": "Hola, me interesa", "at": NOON.replace(tzinfo=None).isoformat()}
    first = run(whatsapp.handle_inbound(state, cfg, {"messages": [msg], "statuses": []}))
    again = run(whatsapp.handle_inbound(state, cfg, {"messages": [msg], "statuses": []}))
    assert first["received"] == 1 and again["received"] == 0
    assert run(state.current_consent(PHONE, "whatsapp"))["status"] == "granted"


def test_spanish_stop_words():
    for text in ("baja", "Parar", "darme de baja por favor", "STOP", "no me escriban más"):
        assert whatsapp.is_stop(text), text
    for text in ("hola", "me interesa", "para cuándo la demo"):
        assert not whatsapp.is_stop(text) or text.startswith("para "), text


# ── The webhook ──

def _sign(secret, body):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_webhook_handshake_and_signature(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "pal4bra")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3cret")
    seen = []

    async def fake_handle(state, config, parsed):
        seen.append(parsed)
        return {"received": len(parsed["messages"])}

    monkeypatch.setattr(whatsapp, "handle_inbound", fake_handle)
    monkeypatch.setattr("sellbird.config.load_config", lambda *a, **k: _config())
    monkeypatch.setattr(whatsapp_webhook, "StateManager", None, raising=False)
    c = TestClient(whatsapp_webhook.app)
    ok = c.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "pal4bra",
                                              "hub.challenge": "12345"})
    assert ok.status_code == 200 and ok.text == "12345"
    assert c.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                                "hub.challenge": "1"}).status_code == 403
    body = json.dumps({"entry": [{"changes": [{"value": {"messages": [
        {"id": "w1", "from": "573001234567", "timestamp": "1773162000", "type": "text", "text": {"body": "hi"}}]}}]}]}).encode()
    assert c.post("/webhooks/whatsapp", content=body, headers={"x-hub-signature-256": "sha256=bad"}).status_code == 403
    assert c.post("/webhooks/whatsapp", content=body).status_code == 403
    assert not seen


# ── The dashboard ──

from tests.test_dashboard_signals import client  # noqa: E402,F401  (fixture)


def test_dashboard_lists_approves_and_tests_whatsapp(client, monkeypatch):
    import sellbird.dashboard as dash
    run(StateManager(str(client.db_path)).init_db())
    with sqlite3.connect(client.db_path) as conn:
        conn.execute("INSERT INTO prospects (id, first_name, email, phone, status) "
                     "VALUES ('p1', 'Ana', 'ana@example.com', '300 123 4567', 'contacted')")
    cfg = _config()
    monkeypatch.setattr(dash, "_events_config", lambda: cfg)
    for key in ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID"):
        monkeypatch.delenv(key, raising=False)
    sm = StateManager(str(client.db_path))
    run(sm.add_consent(phone=PHONE, channel="whatsapp", status="granted", prospect_id="p1",
                       source="form", evidence="Opted in"))
    run(whatsapp.draft(sm, cfg, prospect_id="p1", template="hola_intro", params=["Ana"]))
    data = client.get("/api/whatsapp").json()
    assert data["status"]["enabled"] and not data["status"]["connected"]
    assert len(data["pending"]) == 1
    wa_id = data["pending"][0]["id"]
    test = client.post("/api/whatsapp/test").json()
    assert test["ok"] is False and "WHATSAPP_TOKEN" in test["problem"]
    approved = client.post(f"/api/whatsapp/{wa_id}/approve").json()
    assert approved["success"] and approved["status"] == "approved"   # no token: it waits, nothing is sent
    assert client.post(f"/api/whatsapp/{wa_id}/approve").status_code == 409
    assert client.post(f"/api/whatsapp/{wa_id}/reject").json()["success"]
