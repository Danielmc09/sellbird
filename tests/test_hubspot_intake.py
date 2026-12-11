"""HubSpot sync and reply intake: nothing here reaches HubSpot or sends anything.

HubSpot is a fake behind httpx.MockTransport; webhooks are called in-process."""

import asyncio
import base64
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from sellbird import events, hubspot_sync, intake, whatsapp_webhook
from sellbird.config import HubSpotConfig
from sellbird.integrations.hubspot import HubSpotClient, verify_webhook_v3
from sellbird.models.prospect import Prospect
from sellbird.state import StateManager


def run(coro):
    return asyncio.run(coro)


def cfg():
    return SimpleNamespace(hubspot=HubSpotConfig(enabled=True))


class FakeHubSpot:
    """Contacts keyed by email; records every call."""

    def __init__(self):
        self.contacts = {}
        self.calls = []
        self.throttle_once = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.throttle_once:
            self.throttle_once = False
            return httpx.Response(429, headers={"retry-after": "0"})
        body = json.loads(request.content) if request.content else {}
        path = request.url.path
        self.calls.append((request.method, path))
        if request.method == "POST" and path.endswith("/search"):
            email = body["filterGroups"][0]["filters"][0]["value"]
            c = self.contacts.get(email)
            return httpx.Response(200, json={"results": [c] if c else []})
        if request.method == "POST":
            cid = str(100 + len(self.contacts))
            self.contacts[body["properties"]["email"]] = {"id": cid, "properties": body["properties"]}
            return httpx.Response(201, json={"id": cid})
        if request.method == "PATCH":
            cid = path.rsplit("/", 1)[1]
            for c in self.contacts.values():
                if c["id"] == cid:
                    c["properties"].update(body["properties"])
            return httpx.Response(200, json={"id": cid})
        if request.method == "GET":
            cid = path.rsplit("/", 1)[1]
            for c in self.contacts.values():
                if c["id"] == cid:
                    return httpx.Response(200, json={"properties": c["properties"]})
        return httpx.Response(404)


def make_client(fake, per_second=8.0, sleeps=None):
    async def fake_sleep(s):
        if sleeps is not None:
            sleeps.append(s)
    http = httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
    return HubSpotClient("token-x", per_second=per_second, client=http, sleep=fake_sleep)


async def make_state(tmp_path):
    state = StateManager(str(tmp_path / "t.db"))
    await state.init_db()
    return state


async def add_person(state, email="ana@example.com", phone="", name="Ana"):
    return await state.add_prospect(Prospect(first_name=name, last_name="Doe", title="Gerente", company="Acme",
                                             email=email, email_status="verified", phone=phone))


async def queue_email(state, pid, email="ana@example.com", status="approved"):
    return await state.add_outbox_item(prospect_id=pid, to_email=email, subject="Hola", body="Hola",
                                       send_at="2030-01-01T00:00:00", status=status, campaign_id="c1")


async def outbox_status(state, oid):
    import aiosqlite
    async with aiosqlite.connect(state.db_path) as db:
        async with db.execute("SELECT status FROM outbox WHERE id = ?", (oid,)) as cur:
            return (await cur.fetchone())[0]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("HUBSPOT_TOKEN", "token-x")
    monkeypatch.setenv("HUBSPOT_APP_SECRET", "app-secret")
    monkeypatch.setenv("INTAKE_WEBHOOK_SECRET", "intake-secret")


# ── Eval 3: idempotence ──

def test_same_lead_twice_is_one_write_and_no_duplicate(tmp_path):
    async def go():
        state = await make_state(tmp_path)
        pid = await add_person(state)
        await state.record_event("lead.created", {"person": {"id": pid, "email": "ana@example.com", "stage": "new"}})
        fake = FakeHubSpot()
        client = make_client(fake)
        r1 = await hubspot_sync.tick(state, cfg(), client)
        await state.record_event("lead.created", {"person": {"id": pid, "email": "ana@example.com", "stage": "new"}})
        r2 = await hubspot_sync.tick(state, cfg(), client)
        return fake, r1, r2
    fake, r1, r2 = run(go())
    assert r1["written"] == 1 and r1["created"] == 1
    assert r2["written"] == 0 and r2["skipped"] == 1
    assert len(fake.contacts) == 1
    assert [c for c in fake.calls if c[0] in ("POST",) and not c[1].endswith("/search")] == [("POST", "/crm/v3/objects/contacts")]


def test_existing_contact_is_patched_not_duplicated(tmp_path):
    async def go():
        state = await make_state(tmp_path)
        pid = await add_person(state)
        fake = FakeHubSpot()
        fake.contacts["ana@example.com"] = {"id": "7", "properties": {"email": "ana@example.com"}}
        await state.record_event("stage.changed", {"person": {"id": pid, "email": "ana@example.com", "stage": "talking"}})
        await hubspot_sync.tick(state, cfg(), make_client(fake))
        return fake
    fake = run(go())
    assert ("PATCH", "/crm/v3/objects/contacts/7") in fake.calls
    assert len(fake.contacts) == 1
    assert fake.contacts["ana@example.com"]["properties"]["hs_lead_status"] == "CONNECTED"


# ── Eval 4: a manual move stops the next follow-up ──

def test_manual_move_cancels_the_queued_email(tmp_path):
    async def go():
        state = await make_state(tmp_path)
        pid = await add_person(state)
        oid = await queue_email(state, pid)
        fake = FakeHubSpot()
        client = make_client(fake)
        await state.record_event("lead.created", {"person": {"id": pid, "email": "ana@example.com", "stage": "new"}})
        await hubspot_sync.tick(state, cfg(), client)
        assert await outbox_status(state, oid) == "approved"        # nothing changed by hand yet
        fake.contacts["ana@example.com"]["properties"]["hs_lead_status"] = "DEMO_AGENDADA"
        r = await hubspot_sync.tick(state, cfg(), client)
        return r, await outbox_status(state, oid), await state.hs_link_get(pid)
    r, status, link = run(go())
    assert r["stopped"] == 1 and status == "cancelled" and link["paused"] == 1


def test_a_stop_value_sellbird_wrote_itself_is_not_an_edit(tmp_path):
    async def go():
        state = await make_state(tmp_path)
        pid = await add_person(state)
        oid = await queue_email(state, pid)
        fake = FakeHubSpot()
        client = make_client(fake)
        await state.record_event("stage.changed", {"person": {"id": pid, "email": "ana@example.com", "stage": "meeting_booked"}})
        r = await hubspot_sync.tick(state, cfg(), client)
        r = await hubspot_sync.tick(state, cfg(), client)
        return r, await outbox_status(state, oid)
    r, status = run(go())
    assert r["stopped"] == 0 and status == "approved"


# ── Eval 5: throttling ──

def test_fifty_calls_never_exceed_eight_a_second_and_a_429_is_retried(tmp_path):
    async def go():
        now = [0.0]
        stamps = []
        fake = FakeHubSpot()
        inner = fake.handler

        def handler(request):
            stamps.append(now[0])
            return inner(request)

        async def fake_sleep(s):
            now[0] += s

        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = HubSpotClient("t", client=http, sleep=fake_sleep, clock=lambda: now[0])
        fake.throttle_once = True
        await asyncio.gather(*[client.upsert_contact(f"p{i}@example.com", {"hs_lead_status": "NEW"}) for i in range(25)])
        return stamps, fake
    stamps, fake = run(go())
    assert len(fake.contacts) == 25                         # the 429 was retried, nobody lost
    assert len(stamps) >= 50
    for i, t in enumerate(stamps):                          # any 9 requests span at least one second
        if i + 8 < len(stamps):
            assert stamps[i + 8] - t >= 1.0 - 1e-9


def test_rate_limit_that_never_ends_fails_calmly(tmp_path):
    from sellbird.integrations.hubspot import HubSpotError
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(429)))

    async def nap(s):
        return None
    client = HubSpotClient("t", client=http, sleep=nap)
    with pytest.raises(HubSpotError) as e:
        run(client.find_contact("a@example.com", []))
    assert "t" != str(e.value) and "token" not in str(e.value).lower()


# ── Eval 1: signatures ──

def _hs_sign(url, body, ts_ms):
    src = b"POST" + url.encode() + body + str(ts_ms).encode()
    return base64.b64encode(hmac.new(b"app-secret", src, hashlib.sha256).digest()).decode()


def test_hubspot_webhook_bad_or_missing_signature_is_401_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("SELLBIRD_HOME", str(tmp_path))
    client = TestClient(whatsapp_webhook.app)
    body = json.dumps([{"subscriptionType": "contact.propertyChange", "objectId": 1,
                        "propertyName": "hs_lead_status", "propertyValue": "OPEN_DEAL"}]).encode()
    assert client.post("/webhooks/hubspot", content=body).status_code == 401
    ts = int(time.time() * 1000)
    assert client.post("/webhooks/hubspot", content=body, headers={
        "x-hubspot-request-timestamp": str(ts), "x-hubspot-signature-v3": "AAAA"}).status_code == 401
    assert verify_webhook_v3("app-secret", "POST", "http://x/y", body, str(ts), _hs_sign("http://x/y", body, ts))
    old = ts - 10 * 60 * 1000
    assert not verify_webhook_v3("app-secret", "POST", "http://x/y", body, str(old), _hs_sign("http://x/y", body, old))


def test_hubspot_webhook_signed_pause_stops_the_person(tmp_path, monkeypatch):
    db = str(tmp_path / "w.db")
    monkeypatch.setattr("sellbird.intake_webhook._deps", lambda: (StateManager(db), cfg()))
    monkeypatch.setenv("HUBSPOT_WEBHOOK_URL", "https://crm.example.com/webhooks/hubspot")

    async def setup():
        state = StateManager(db)
        await state.init_db()
        pid = await add_person(state)
        oid = await queue_email(state, pid)
        await state.hs_link_set(pid, hubspot_id="55", last_written="NEW")
        return pid, oid
    pid, oid = run(setup())
    body = json.dumps([{"subscriptionType": "contact.propertyChange", "objectId": 55,
                        "propertyName": "hs_lead_status", "propertyValue": "Demo agendada"},
                       {"subscriptionType": "deal.creation", "objectId": 9}]).encode()
    ts = int(time.time() * 1000)
    r = TestClient(whatsapp_webhook.app).post("/webhooks/hubspot", content=body, headers={
        "x-hubspot-request-timestamp": str(ts),
        "x-hubspot-signature-v3": _hs_sign("https://crm.example.com/webhooks/hubspot", body, ts)})
    assert r.status_code == 200 and r.json()["handled"] == 1
    assert run(outbox_status(StateManager(db), oid)) == "cancelled"


def test_email_reply_webhook_requires_signature(tmp_path, monkeypatch):
    db = str(tmp_path / "e.db")
    monkeypatch.setattr("sellbird.intake_webhook._deps", lambda: (StateManager(db), cfg()))

    async def setup():
        state = StateManager(db)
        await state.init_db()
        return await add_person(state)
    pid = run(setup())
    body = json.dumps({"email": "ana@example.com", "text": "Me interesa, cuanto cuesta?"}).encode()
    client = TestClient(whatsapp_webhook.app)
    assert client.post("/webhooks/email-reply", content=body).status_code == 401
    assert client.post("/webhooks/email-reply", content=body, headers={"sellbird-signature": "t=1,v1=00"}).status_code == 401

    async def intents():
        return await StateManager(db).get_intents()
    assert run(intents()) == []
    r = client.post("/webhooks/email-reply", content=body,
                    headers={"sellbird-signature": events.sign("intake-secret", body)})
    assert r.status_code == 200 and r.json()["intent"] == "INTERESTED"
    assert [i["intent"] for i in run(intents())] == ["INTERESTED"]


def test_unknown_signed_payload_is_200_without_action(tmp_path, monkeypatch):
    db = str(tmp_path / "u.db")
    monkeypatch.setattr("sellbird.intake_webhook._deps", lambda: (StateManager(db), cfg()))
    body = b'{"hello": "world"}'
    r = TestClient(whatsapp_webhook.app).post("/webhooks/email-reply", content=body,
                                              headers={"sellbird-signature": events.sign("intake-secret", body)})
    assert r.status_code == 200 and r.json()["intent"] is None


# ── Eval 2: the classifier ──

CASES = [
    ("Me interesa, cuanto cuesta el plan?", "INTERESTED"),
    ("Parce listo, agendemos una llamada el martes", "INTERESTED"),
    ("Mandame la info por favor, quiero saber mas", "INTERESTED"),
    ("Esta muy caro para nosotros, no tenemos presupuesto", "OBJECTION"),
    ("Ahora no es el momento, escribame mas adelante", "OBJECTION"),
    ("Ya tenemos un CRM y no lo necesitamos", "OBJECTION"),
    ("Habla con mi socio Carlos, el es quien decide", "REFERRAL"),
    ("Te paso con la encargada de marketing", "REFERRAL"),
    ("Escribele a la gerente, ella maneja eso", "REFERRAL"),
    ("No me interesa, gracias", "OPT_OUT"),
    ("Dejen de escribirme por favor", "OPT_OUT"),
    ("Esto es spam, me doy de baja", "OPT_OUT"),
]


def test_classifier_hits_every_simulated_reply():
    got = [(t, (intake.classify(t) or {}).get("intent")) for t, _ in CASES]
    misses = [(t, g, w) for (t, g), (_, w) in zip(got, CASES) if g != w]
    assert len(misses) <= 1, misses          # at least 11 of 12 (90 %)
    assert not misses                         # and in fact all of them


def test_a_no_is_never_read_as_interest_and_noise_is_left_alone():
    assert intake.classify("no me interesa")["intent"] == "OPT_OUT"
    assert intake.classify("Gracias por escribir, buen dia") is None
    assert intake.classify("") is None


def test_actions_per_intent(tmp_path):
    async def go():
        state = await make_state(tmp_path)
        a = await add_person(state, "a@example.com", phone="+573001112233", name="A")
        b = await add_person(state, "b@example.com", name="B")
        oa, ob = await queue_email(state, a, "a@example.com"), await queue_email(state, b, "b@example.com")
        r1 = await intake.apply(state, a, "email", "No me interesa, dejen de escribirme")
        r2 = await intake.apply(state, b, "whatsapp", "Me interesa, llamame")
        person_b = await state.get_prospect(b)
        return (r1, r2, await outbox_status(state, oa), await outbox_status(state, ob),
                await state.get_intents(status="open"), person_b.stage if hasattr(person_b, "stage") else None,
                await state.get_prospect(a))
    r1, r2, sa, sb, open_tasks, stage_b, person_a = run(go())
    assert r1["intent"] == "OPT_OUT" and sa == "cancelled" and person_a.status == "opted_out"
    assert r2["intent"] == "INTERESTED" and r2["task"] == "call_them" and sb == "cancelled"
    assert [t["intent"] for t in open_tasks] == ["INTERESTED"]       # a stop leaves no task for a person


def test_whatsapp_reply_with_a_soft_no_revokes_consent(tmp_path):
    from sellbird import whatsapp
    from sellbird.config import WhatsAppConfig

    async def go():
        state = await make_state(tmp_path)
        pid = await add_person(state, phone="+573001234567")
        conf = SimpleNamespace(whatsapp=WhatsAppConfig(enabled=True), icp=SimpleNamespace(country_code="co"),
                               texting=SimpleNamespace(default_country_code="57"))
        parsed = {"messages": [{"from": "573001234567", "id": "wamid.1", "text": "No me interesa", "at": "2026-03-10T12:00:00"}],
                  "statuses": []}
        rep = await whatsapp.handle_inbound(state, conf, parsed)
        return rep, await state.current_consent("+573001234567", "whatsapp")
    rep, consent_row = run(go())
    assert rep["opted_out"] == 1
    assert consent_row is None or consent_row["status"] == "revoked"


def test_nothing_is_stored_of_what_they_wrote(tmp_path):
    async def go():
        state = await make_state(tmp_path)
        pid = await add_person(state)
        await intake.apply(state, pid, "email", "Me interesa pero llamen a mi casa 3001234567")
        return (await state.get_intents())[0]
    row = run(go())
    assert "3001234567" not in json.dumps(row, default=str)
