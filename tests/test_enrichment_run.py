"""The Enrich button always answers: what it started, or why it could not."""
import asyncio
import time

from tests.test_dashboard_signals import client  # noqa: F401  (fixture)

from sellbird import dashboard as dash
from sellbird import enrichment
from sellbird.config import EnvConfig


def _named(monkeypatch, name="Empresa Ejemplo"):
    monkeypatch.setattr(dash, "_company_named", lambda config: bool(name))


def _add_company(client, domain="example.com"):
    import sqlite3
    db = sqlite3.connect(client.db_path)
    db.execute("INSERT INTO companies (id, name, domain, source) VALUES ('c1','Casa Ejemplo',?, 'discover:x')", (domain,))
    db.commit()
    db.close()


def test_without_company_name_it_says_so(client, monkeypatch):
    _named(monkeypatch, "")
    r = client.post("/api/enrichment/run").json()
    assert r["success"] is False and r["needs_company"] and "nombre de tu empresa" in r["message"]


def test_nothing_to_do_says_why(client, monkeypatch):
    _named(monkeypatch)
    r = client.post("/api/enrichment/run").json()
    assert r["success"] is False and "nada pendiente" in r["message"]


def test_starts_and_reports_progress(client, monkeypatch):
    _named(monkeypatch)
    client.post("/api/enrichment/run")   # creates the database
    _add_company(client)

    async def fake(state, config, env, report, batches=4):
        report.update({"stage": "done", "sites_read": 1, "companies_searched": 1, "people_found": 0})
    monkeypatch.setattr(enrichment, "run_manual", fake)
    r = client.post("/api/enrichment/run").json()
    assert r["success"] and "Iniciado" in r["message"] and r["sites"] == 1 and r["companies"] == 1
    for _ in range(20):
        st = client.get("/api/enrichment/status").json()
        if not st["running"]:
            break
        time.sleep(0.1)
    assert st["report"]["stage"] == "done" and st["report"]["sites_read"] == 1


def test_missing_keys_are_named_with_where_to_set_them():
    notes = enrichment.manual_notes(EnvConfig(), None, 0, 3, False, True)
    text = " ".join(n["text"] for n in notes)
    assert "BRAVE_API_KEY" in text and "REOON_API_KEY" in text and "horario tranquilo" in text.lower()


def test_failure_is_reported_not_swallowed(tmp_path):
    from sellbird.state import StateManager

    async def go():
        s = StateManager(str(tmp_path / "t.db"))
        await s.init_db()
        rep = {}
        await enrichment.run_manual(s, object(), EnvConfig(), rep)  # a broken config
        return rep
    rep = asyncio.run(go())
    assert rep["stage"] == "failed" and rep["error"]


def test_sites_read_counts_real_reads_not_attempts(client, monkeypatch):
    import sqlite3
    _named(monkeypatch)
    client.get("/api/signals")   # creates the database and seeds the signal vocabulary
    db = sqlite3.connect(client.db_path)
    db.execute("INSERT INTO companies (id, name, domain, source) VALUES ('c1','A','a.example','x')")
    db.execute("INSERT INTO companies (id, name, domain, source) VALUES ('c2','B','b.example','x')")
    db.execute("INSERT INTO observations (id, company_id, signal_code, collector, run_id) "
               "VALUES ('o1','c1','SITE_EMAIL','profile','r1')")
    db.commit()
    db.close()
    from sellbird.state import StateManager
    st = StateManager(client.db_path)
    assert asyncio.run(enrichment._sites_read(st, "r1")) == 1
    assert asyncio.run(enrichment._sites_read(st, "other")) == 0
