"""«Hoy te toca»: who to contact today and by which channel, from what already happened."""
import asyncio
import json
from datetime import datetime, timedelta, timezone

from sellbird.config import load_config
from sellbird.register import sqlite_query
from sellbird.state import StateManager
from sellbird.today_list import todo

NOW = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)


def ago(days):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


async def _seed(tmp_path):
    s = StateManager(str(tmp_path / "t.db"))
    await s.init_db()
    people = [  # id, name, phone, email_status
        ("p_reply", "Ana", "", "verified"), ("p_wa", "Beto", "+573001112233", "verified"),
        ("p_call", "Cami", "+573001112244", "verified"), ("p_first", "Dani", "+573001112255", ""),
        ("p_recent", "Edu", "+573001112266", "verified"), ("p_done", "Fabi", "+573001112277", "verified"),
        ("p_lost", "Gabi", "+573001112288", "verified")]
    async with s._connect() as db:
        for pid, name, phone, es in people:
            await db.execute("INSERT INTO prospects (id, first_name, last_name, title, company, phone, email_status, status) "
                             "VALUES (?, ?, 'Ejemplo', 'Gerente', 'Co Ejemplo', ?, ?, ?)",
                             (pid, name, phone, es, "lost" if pid == "p_lost" else "new"))
        for pid, days in (("p_wa", 3), ("p_call", 6), ("p_recent", 1), ("p_done", 4), ("p_lost", 9), ("p_reply", 2)):
            await db.execute("INSERT INTO outbox (id, prospect_id, step, status, sent_at) VALUES (?, ?, 1, 'sent', ?)",
                             ("o_" + pid, pid, ago(days)))
        await db.execute("INSERT INTO conversations (id, prospect_id, status, intent, thread_json) VALUES "
                         "('cv', 'p_reply', 'open', 'interested', ?)",
                         (json.dumps([{"sender": "sellbird", "content": "hola"}, {"sender": "prospect", "content": "cuánto cuesta"}]),))
        await db.execute("INSERT INTO contact_log (id, prospect_id, channel, outcome, created_at) "
                         "VALUES ('l1', 'p_done', 'whatsapp_personal', 'no_reply', ?)", (ago(1),))
        await db.commit()
    return s


def test_each_person_gets_the_right_next_step(tmp_path):
    async def go():
        await _seed(tmp_path)
        return await todo(sqlite_query(tmp_path / "t.db"), load_config(), now=NOW)
    items = asyncio.run(go())
    by = {i["prospect_id"]: i for i in items}
    assert by["p_reply"]["action"] == "Responder" and by["p_reply"]["rank"] == 1
    assert by["p_wa"]["channel"] == "whatsapp"
    assert by["p_call"]["channel"] == "call"
    assert by["p_first"]["action"] == "Primer contacto"
    assert "p_recent" not in by      # too soon after the email
    assert "p_done" not in by        # already wrote on WhatsApp
    assert "p_lost" not in by        # out of the pipeline
    assert [i["rank"] for i in items] == sorted(i["rank"] for i in items)


def test_calls_per_day_is_respected_and_snooze_hides(tmp_path):
    async def go():
        await _seed(tmp_path)
        cfg = load_config()
        cfg.cadence.calls_per_day = 0
        q = sqlite_query(tmp_path / "t.db")
        no_calls = await todo(q, cfg, now=NOW)
        snoozed = await todo(q, load_config(), snoozed={"p_wa": (NOW + timedelta(hours=5)).isoformat()}, now=NOW)
        return no_calls, snoozed
    no_calls, snoozed = asyncio.run(go())
    assert all(i["channel"] != "call" for i in no_calls)
    assert "p_wa" not in {i["prospect_id"] for i in snoozed}


from tests.test_dashboard_signals import client  # noqa: E402,F401  (fixture)


def test_endpoint_lists_and_snoozes(client):
    async def seed():
        s = StateManager(str(client.db_path))
        await s.init_db()
        async with s._connect() as db:
            await db.execute("INSERT INTO prospects (id, first_name, last_name, company, phone, email_status, status) "
                             "VALUES ('p1', 'Ana', 'Ejemplo', 'Co Ejemplo', '+573001112233', '', 'new')")
            await db.commit()
    asyncio.run(seed())
    items = client.get("/api/today/todo").json()["items"]
    assert [i["prospect_id"] for i in items] == ["p1"] and items[0]["action"] == "Primer contacto"
    assert client.post("/api/today/snooze", json={"prospect_id": "p1"}).json()["success"]
    assert client.get("/api/today/todo").json()["items"] == []
    assert client.post("/api/today/snooze", json={}).status_code == 400
