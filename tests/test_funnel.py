"""SPEC 11: the funnel is counted from what is stored, by avatar and channel."""
import asyncio

from sellbird.funnel import funnel
from sellbird.register import sqlite_query
from sellbird.state import StateManager

from tests.test_dashboard_signals import client  # noqa: F401  (fixture)


async def _seed(path):
    s = StateManager(str(path))
    await s.init_db()
    rows = [("a", "A1", "new"), ("b", "A1", "talking"), ("c", "A1", "meeting_booked"), ("d", "A2", "won"), ("e", "", "new")]
    async with s._connect() as db:
        for pid, av, stage in rows:
            await db.execute("INSERT INTO prospects (id, first_name, last_name, avatar, stage) VALUES (?, 'X', 'Ejemplo', ?, ?)",
                             (pid, av, stage))
        await db.execute("INSERT INTO outbox (id, prospect_id, step, status, sent_at) VALUES ('o1', 'a', 1, 'sent', '2026-12-01')")
        await db.execute("INSERT INTO contact_log (id, prospect_id, channel, outcome) VALUES ('l1', 'b', 'call', 'replied')")
        await db.execute("INSERT INTO enrichment_steps (id, company_id, tool, cost_usd) VALUES ('s1', 'c1', 'brave', 1.0)")
        await db.commit()


def test_counts_rates_channels_and_cost(tmp_path):
    asyncio.run(_seed(tmp_path / "t.db"))
    q = sqlite_query(tmp_path / "t.db")
    d = asyncio.run(funnel(q, ""))
    n = {s["key"]: s["count"] for s in d["steps"]}
    assert n == {"people": 5, "reached": 2, "replied": 3, "meeting": 2, "won": 1}
    assert d["by_channel"]["email"] == 1 and d["by_channel"]["call"] == 1
    assert d["cost"]["spent_usd"] == 1.0 and d["cost"]["per_answer_usd"] == 0.33
    assert d["avatars"] == ["A1", "A2"]
    a1 = asyncio.run(funnel(q, "A1"))
    assert {s["key"]: s["count"] for s in a1["steps"]}["people"] == 3 and a1["cost"] is None


def test_no_data_is_not_zero_percent(tmp_path):
    async def go():
        s = StateManager(str(tmp_path / "e.db"))
        await s.init_db()
        return await funnel(sqlite_query(tmp_path / "e.db"), "")
    d = asyncio.run(go())
    assert all(s["rate"] is None for s in d["steps"]) and d["cost"]["per_answer_usd"] is None


def test_endpoint(client):
    r = client.get("/api/funnel?avatar=a1").json()
    assert r["avatar"] == "A1" and len(r["steps"]) == 5
