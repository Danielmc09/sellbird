"""Fixes from the walk-through from zero: a person added by hand brings their
company into Empresas, the WhatsApp sent by hand shows on their page, and the
page title matches the menu. Every name is made up."""

import asyncio
import re
import sqlite3
from pathlib import Path

from sellbird.state import StateManager
from tests.test_dashboard_signals import client  # noqa: F401  (fixture)

WEB = Path(__file__).resolve().parent.parent / "sellbird" / "web"


def _seed(db):
    asyncio.run(StateManager(str(db)).init_db())


def _rows(db, query, params=()):
    with sqlite3.connect(db) as conn:
        return conn.execute(query, params).fetchall()


def test_a_person_added_by_hand_creates_their_company_once(client):
    _seed(client.db_path)
    a = client.post("/api/interviews/contact", json={
        "name": "Ana Demo", "company": "Inmobiliaria Demo", "phone": "300 123 4567"}).json()
    b = client.post("/api/interviews/contact", json={
        "name": "Luis Demo", "company": "  inmobiliaria   demo ", "phone": "300 765 4321"}).json()
    assert a["success"] and b["success"]
    companies = _rows(client.db_path, "SELECT id, name FROM companies")
    assert len(companies) == 1 and companies[0][1] == "Inmobiliaria Demo"
    linked = _rows(client.db_path, "SELECT company_id FROM prospects ORDER BY created_at")
    assert {r[0] for r in linked} == {companies[0][0]}
    listed = client.get("/api/companies").json()
    assert [c["name"] for c in listed] == ["Inmobiliaria Demo"] and listed[0]["contact_count"] == 2


def test_a_lead_added_by_hand_also_creates_the_company_and_no_name_makes_none(client):
    _seed(client.db_path)
    r = client.post("/api/leads", json={"email": "dana@example.com", "name": "Dana Demo",
                                        "company": "Casas Ejemplo", "message": "Hola"}).json()
    assert r["success"]
    assert [x[0] for x in _rows(client.db_path, "SELECT name FROM companies")] == ["Casas Ejemplo"]
    client.post("/api/interviews/contact", json={"name": "Sin Empresa", "phone": "300 222 3344"})
    assert len(_rows(client.db_path, "SELECT id FROM companies")) == 1


def test_a_whatsapp_sent_by_hand_shows_on_the_persons_page(client):
    _seed(client.db_path)
    pid = client.post("/api/interviews/contact", json={
        "name": "Ana Demo", "phone": "300 123 4567"}).json()["prospect_id"]
    assert client.get(f"/api/prospects/{pid}").json()["whatsapp_sent"] == []
    assert client.post(f"/api/prospects/{pid}/whatsapp/sent").status_code == 200
    assert len(client.get(f"/api/prospects/{pid}").json()["whatsapp_sent"]) == 1


def test_the_follow_up_page_is_called_the_same_as_the_menu():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    block = html[html.index('<div id="numbers"'):]
    assert re.search(r"<h1[^>]*>Follow-up</h1>", block[:400])
    es = (WEB / "i18n-es-4.js").read_text(encoding="utf-8")
    assert '"Follow-up": "Seguimiento"' in es
    guide = (WEB / "guide.js").read_text(encoding="utf-8")
    assert "Ir a Números" not in guide and "t: 'Números'" not in guide
