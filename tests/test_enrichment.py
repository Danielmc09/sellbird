"""SPEC 08, phase 1: the enrichment ledger, completeness and the daily limit."""
import asyncio

from tests.test_dashboard_signals import client  # noqa: F401  (fixture)

from sellbird.config import EnrichmentConfig
from sellbird.enrichment import completeness, daily_cap_usd, record_step, steps_for
from sellbird.state import StateManager




def test_empty_company_is_zero_and_not_complete():
    r = completeness({}, [], {})
    assert r["percent"] == 0 and not r["complete"] and len(r["missing"]) == 8


def test_complete_needs_site_role_and_a_working_channel():
    c = {"profile_checked_at": "2026-01-01", "industry": "Inmobiliaria"}
    ps = [{"first_name": "Ana", "last_name": "Ejemplo", "title": "Gerente",
           "email_status": "verified", "status": "new"}]
    r = completeness(c, ps, {"phone": "+57 300 000 0000"})
    assert r["complete"] and r["percent"] == 75  # site, phone, person, role, email, sector
    ps[0]["email_status"] = "guess"
    assert not completeness(c, ps, {"phone": "x"})["complete"]
    assert completeness(c, ps, {"whatsapp": "+57 300 000 0000"})["complete"]


def test_lost_person_does_not_count():
    ps = [{"first_name": "Ana", "title": "Gerente", "email_status": "verified", "status": "lost"}]
    r = completeness({"profile_checked_at": "x"}, ps, {})
    assert "Person named" in r["missing"] and not r["complete"]


def test_ledger_and_timeline(tmp_path):
    asyncio.run(_ledger(tmp_path))


async def _ledger(tmp_path):
    from sellbird.register import sqlite_query
    s = StateManager(str(tmp_path / "t.db"))
    await s.init_db()
    async with s._connect() as db:
        await db.execute("INSERT INTO companies (id, name, domain, source) VALUES ('c1','Casa Ejemplo','example.com','discover:apify_maps')")
        await db.commit()
    await record_step(s, "c1", "brave", "Nobody credible found", [], 0.0)
    steps = await steps_for(sqlite_query(tmp_path / "t.db"), "c1")
    assert [x["tool"] for x in steps] == ["apify", "brave"]


def test_daily_cap_default_and_override(tmp_path):
    asyncio.run(_cap(tmp_path))


async def _cap(tmp_path):
    s = StateManager(str(tmp_path / "t.db"))
    await s.init_db()
    cfg = type('C', (), {'enrichment': EnrichmentConfig()})()
    assert await daily_cap_usd(s, cfg) == 0.0
    await s.set_setting("enrichment_daily_cap_usd", "5")
    assert await daily_cap_usd(s, cfg) == 5.0


def test_cap_endpoint(client):
    r = client.get("/api/enrichment/settings")
    assert r.status_code == 200 and r.json()["daily_cap_usd"] == 0.0
    assert client.post("/api/enrichment/settings", json={"daily_cap_usd": 3}).json()["daily_cap_usd"] == 3
    assert client.post("/api/enrichment/settings", json={"daily_cap_usd": -1}).status_code == 400
    assert client.post("/api/enrichment/settings", json={"daily_cap_usd": "x"}).status_code == 400


def test_brave_stops_at_free_allowance_unless_cap_is_raised(tmp_path):
    asyncio.run(_brave(tmp_path))


async def _brave(tmp_path):
    from sellbird.config import EnrichmentConfig
    from sellbird.enrichment import apify_allowed, brave_allowed, free_status
    s = StateManager(str(tmp_path / "t.db"))
    await s.init_db()
    cfg = type("C", (), {"enrichment": EnrichmentConfig(free_monthly_brave_searches=2)})()
    assert await brave_allowed(s, cfg)
    for _ in range(2):
        await s.log_action("brave_search", "scout", {"company_id": "x"})
    assert (await free_status(s, cfg))["brave"]["left"] == 0
    assert not await brave_allowed(s, cfg)
    await s.set_setting("enrichment_daily_cap_usd", "1")
    assert await brave_allowed(s, cfg)
    await s.set_setting("enrichment_daily_cap_usd", "0")
    assert "free Apify allowance" in await apify_allowed(s, cfg, 6.0)
    assert await apify_allowed(s, cfg, 1.0) == ""


def test_start_says_what_is_missing_without_a_terminal(client, monkeypatch):
    """Starting the engine with the template company name tells the person where to fill it in."""
    import sellbird.main as m
    monkeypatch.setattr(m, "_needs_setup", lambda: True)
    monkeypatch.setattr(m, "_setup_gap", lambda: "company")
    msg = client.post("/api/sellbird/start").json()["message"]
    assert "Your company" in msg and "terminal" not in msg
    monkeypatch.setattr(m, "_setup_gap", lambda: "keys")
    assert "terminal" not in client.post("/api/sellbird/start").json()["message"]


def test_company_name_can_be_saved_from_the_panel(tmp_path):
    from sellbird.offer import save_company
    f = tmp_path / "sellbird.local.yaml"
    f.write_text("persona:\n  name: Pat\n  company: Your Company\n", encoding="utf-8")
    assert save_company(f, "persona", {"company": "Quolix"}) == {"company": "Quolix"}
    assert "company: Quolix" in f.read_text(encoding="utf-8")
