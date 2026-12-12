"""Brave Search owner lookup: names a person only when a result ties them to this business."""
import asyncio
import sqlite3

from tests.test_dashboard_signals import client  # noqa: F401  (fixture)

from sellbird.collectors import brave
from sellbird.config import BraveConfig, EnvConfig


def _res(title, desc, url="https://directory.example.com/casa"):
    return {"title": title, "description": desc, "url": url}


def test_reads_a_legal_representative_in_the_registry_style():
    found = brave.people_from_results(
        [_res("Casa Ejemplo SAS - Registro", "Casa Ejemplo SAS. Representante legal: JUAN PEREZ GOMEZ. Bogotá.")],
        "casaejemplo.example.com", "Casa Ejemplo")
    assert found and found[0]["first_name"] == "Juan" and found[0]["title"] == "Representante legal"
    assert found[0]["owner"] and found[0]["source"] == "brave_search" and found[0]["evidence_url"].startswith("https://")


def test_reads_name_then_role_and_founded_by():
    found = brave.people_from_results(
        [_res("Casa Ejemplo", "Ana Gómez, propietaria de Casa Ejemplo, abrió en 2010."),
         _res("Casa Ejemplo inmobiliaria", "Inmobiliaria fundada por Luis Rojas en Bogotá.")],
        "casaejemplo.example.com", "Casa Ejemplo")
    names = {(p["first_name"], p["title"]) for p in found}
    assert ("Ana", "Propietaria") in names and ("Luis", "Fundador") in names


def test_ignores_results_about_another_business():
    assert brave.people_from_results(
        [_res("Otra Empresa", "Gerente general: Carlos Mora. Otra Empresa SAS.")],
        "casaejemplo.example.com", "Casa Ejemplo") == []


def test_no_key_means_no_search():
    class State:
        async def log_action(self, *a, **k):
            raise AssertionError("must not search")
    cfg = type("C", (), {"brave": BraveConfig(), "icp": None})()
    assert asyncio.run(brave.find_owner(State(), EnvConfig(), cfg, "c1", "x.example.com", "X")) == []


def test_the_daily_cap_stops_searches(monkeypatch):
    calls = []

    async def today(state):
        return 3

    async def never(*a, **k):
        calls.append(1)
        return []
    monkeypatch.setattr(brave, "searches_today", today)
    monkeypatch.setattr(brave, "search", never)
    cfg = type("C", (), {"brave": BraveConfig(max_daily_searches=3), "icp": None})()
    env = EnvConfig(brave_api_key="k")
    assert asyncio.run(brave.find_owner(object(), env, cfg, "c1", "x.example.com", "X")) == []
    assert not calls


def test_the_key_never_leaves_for_another_host():
    assert brave.BRAVE_URL.startswith("https://api.search.brave.com/")


def test_counts_come_from_the_database(tmp_path):
    from sellbird.state import StateManager

    async def go():
        st = StateManager(str(tmp_path / "s.db"))
        await st.init_db()
        assert await brave.searches_today(st) == 0
        await st.log_action(brave.ACTION_TYPE, "scout", {"company_id": "c1", "results": 3})
        assert await brave.searches_today(st) == 1
        assert await brave.recently_searched(st, "c1") and not await brave.recently_searched(st, "c2")
    asyncio.run(go())


def test_the_test_button_searches_once_saves_nothing_and_never_leaks_the_key(client, monkeypatch):
    import sellbird.collectors.brave as b
    from sellbird import dashboard as dash

    async def fake(key, query, country="", language="es"):
        assert key == "secret-key"
        return [{"title": "Casa Ejemplo", "url": "https://d.example.com/x",
                 "description": "Casa Ejemplo SAS. Representante legal: JUAN PEREZ GOMEZ."}]
    monkeypatch.setattr(b, "search", fake)
    monkeypatch.setenv("BRAVE_API_KEY", "secret-key")
    from sellbird.state import StateManager
    asyncio.run(StateManager(str(dash.DB_PATH)).init_db())
    r = client.post("/api/brave/test", json={}).json()
    assert r["success"] is False and "company" in r["message"]     # no companies in the fixture
    assert "secret-key" not in str(r)
    c = sqlite3.connect(dash.DB_PATH)
    c.execute("INSERT INTO companies (id,name,domain,website,industry,location,source,created_at) "
              "VALUES ('c1','Casa Ejemplo','casa.example.com','https://casa.example.com','x','Bogotá','discover:osm',datetime('now'))")
    c.commit(); c.close()
    r = client.post("/api/brave/test", json={}).json()
    assert r["success"] and r["people"][0]["title"] == "Representante legal" and r["searches_today"] == 1
    assert "secret-key" not in str(r)
    again = client.post("/api/brave/test", json={}).json()
    assert again["searches_today"] == 2          # counted, but the company is not marked as searched
