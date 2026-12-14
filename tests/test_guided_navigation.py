"""Guía con «Anterior», pasos saltados reabribles, y «Enviar mensaje» en tres pasos (SPEC 14)."""
import asyncio
import json
import re
import sqlite3
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import sellbird.dashboard as dash
from sellbird.journey import journey
from sellbird.state import StateManager

WEB = Path(__file__).resolve().parent.parent / "sellbird" / "web"
ORIGIN = "http://127.0.0.1:5555"
APP = (WEB / "app.js").read_text(encoding="utf-8")


def _fn(name: str) -> str:
    start = APP.index(f"function {name}(")
    depth, i = 0, APP.index("{", start)
    while True:
        depth += APP[i] == "{"
        depth -= APP[i] == "}"
        i += 1
        if depth == 0:
            return APP[start:i]


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    db = tmp_path / "data" / "sellbird.db"
    monkeypatch.setattr(dash, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(dash, "DB_PATH", db)
    monkeypatch.setattr(dash, "PID_FILE", tmp_path / "data" / "sellbird.pid")
    monkeypatch.setattr(dash, "LOG_FILE", tmp_path / "data" / "sellbird.log")
    dash.token_store.configure(tmp_path / "data" / "dashboard-token")
    asyncio.run(StateManager(db_path=str(db)).init_db())
    with TestClient(dash.app, base_url=ORIGIN, headers={"Authorization": f"Bearer {dash.token_store.get()}"}) as c:
        yield c


def test_a_skipped_step_is_marked_skipped_and_can_be_reopened(client):
    client.post("/api/journey/skip", json={"step": "ideal"})
    steps = {s["id"]: s for s in client.get("/api/journey").json()}
    assert steps["ideal"]["skipped"] is True
    assert client.post("/api/journey/unskip", json={"step": "ideal"}).json()["success"]
    steps = {s["id"]: s for s in client.get("/api/journey").json()}
    assert steps["ideal"]["skipped"] is False and steps["ideal"]["state"] != "done"
    assert client.post("/api/journey/unskip", json={}).status_code == 400


def test_skipped_steps_do_not_look_done_in_the_data():
    out = journey({"skipped": ["ideal"], "company_named": True, "tools_connected": True})
    by = {s["id"]: s for s in out}
    assert by["ideal"]["skipped"] and not by["connect"]["skipped"]


def test_the_guide_can_go_back_and_come_back_from_anywhere():
    for fn in ("wizShow", "wizUnskip", "updateWizFab", "refreshWizFab"):
        assert f"function {fn}(" in APP or f"async function {fn}(" in APP, fn
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="wiz-fab"' in html
    assert "← Anterior" in APP and "Hacer este paso ahora" in APP


def test_the_dock_restarts_a_place_and_a_person_is_never_where_it_returns_to():
    goTab = _fn("goTab")
    assert "_firstOf(place)" in goTab and "currentTab === 'person'" in goTab
    assert "if (!s.parent) _lastScreen[s.place] = id" in APP


def test_the_person_page_has_its_own_back_button_and_the_three_step_flow():
    assert "Volver a Personas" in _fn("personHtml")
    for name in ("Paso 1 · Revisa", "Paso 2 · ¿Por dónde", "Paso 3 · Envía por correo", "Paso 3 · Envía por WhatsApp",
                 "Aprobar y enviar", "Ya lo envié"):
        assert name in APP, name
    # Nothing is sent from the flow itself: email goes through approval, WhatsApp is sent by the person.
    flow = APP[APP.index("// ── Enviar mensaje"):APP.index("function personGo")]
    assert "/api/outbox/" in flow and "/approve" in flow and "/whatsapp/sent" in flow
    assert "/api/outbox/approve-all" not in flow


def test_apify_not_answering_is_not_blamed_on_the_token():
    code = _fn("apifyWhy") + ";console.log(JSON.stringify([apifyWhy('Apify did not answer (ConnectError)')," \
           "apifyWhy('Apify 401: check APIFY_TOKEN and your Apify credit.'),apifyWhy('')]))"
    out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert "no respondió" in out[0] and "clave puede estar bien" in out[0]
    assert "rechazó la clave" in out[1]
    assert "conexión" in out[2]


def test_sites_tried_but_not_read_do_not_count_as_read(client, tmp_path):
    from sellbird.register import build_register
    db = tmp_path / "data" / "sellbird.db"
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO companies (id, name, domain, profile_checked_at) VALUES ('c1','Casa Demo','casademo.example.com', CURRENT_TIMESTAMP)")
    from sellbird.config import load_config

    async def run():
        async def q(sql, args=()):
            con = sqlite3.connect(db)
            con.row_factory = sqlite3.Row
            try:
                return [dict(r) for r in con.execute(sql, args)]
            finally:
                con.close()
        return await build_register(q, load_config())
    row = asyncio.run(run())[0]
    assert "Website read" in row["completeness_missing"]
    assert "could not be read" in row["why_not_contacted"]
