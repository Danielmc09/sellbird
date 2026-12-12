"""Interview avatars, referrals and contacts kept by hand."""

import asyncio
import sqlite3
from pathlib import Path

import yaml

from sellbird import interviews
from sellbird.config import SellbirdConfig
from sellbird.state import StateManager
from tests.test_dashboard_signals import client  # noqa: F401  (fixture)

REPO = Path(__file__).resolve().parent.parent


def _cfg(**section):
    data = yaml.safe_load((REPO / "sellbird.yaml").read_text(encoding="utf-8"))
    if section:
        data["interviews"] = section
    return SellbirdConfig(**data)


def _seed(db):
    asyncio.run(StateManager(str(db)).init_db())


def _sql(db, query, params=()):
    with sqlite3.connect(db) as conn:
        rows = conn.execute(query, params).fetchall()
        conn.commit()
    return rows


def test_thirty_interviews_split_over_four_avatars_without_losing_one():
    goals = interviews.goals(_cfg())
    assert [g["id"] for g in goals] == ["A1", "A2", "A3", "A4"]
    assert [g["interviews_goal"] for g in goals] == [8, 8, 7, 7]
    assert sum(g["contacts_goal"] for g in goals) == 120


def test_an_avatars_own_goal_wins_over_the_even_split():
    goals = interviews.goals(_cfg(avatars=[{"id": "a1", "name": "Dueño", "interviews": 12, "contacts": 40}, {"id": "A2"}]))
    assert goals[0]["id"] == "A1" and goals[0]["interviews_goal"] == 12 and goals[0]["contacts_goal"] == 40
    assert goals[1]["interviews_goal"] == 15


def test_a_manual_contact_needs_a_name_and_a_way_to_reach_them(client):
    _seed(client.db_path)
    assert client.post("/api/interviews/contact", json={"name": "", "phone": "300 111 2233"}).status_code == 400
    assert client.post("/api/interviews/contact", json={"name": "Laura Gómez"}).status_code == 400
    r = client.post("/api/interviews/contact", json={
        "name": "Laura Gómez", "company": "Inmobiliaria Ejemplo", "phone": "300 111 2233",
        "avatar": "a2", "referred_by": "Pat Example"}).json()
    assert r["success"] and r["new_person"]
    row = _sql(client.db_path, "SELECT phone, avatar, referred_by, lead_source FROM prospects WHERE id = ?", (r["prospect_id"],))[0]
    assert row == ("+573001112233", "A2", "Pat Example", "referral")
    again = client.post("/api/interviews/contact", json={"name": "Laura", "phone": "+57 300 111 2233", "avatar": "A3"}).json()
    assert again["prospect_id"] == r["prospect_id"] and not again["new_person"]
    assert _sql(client.db_path, "SELECT avatar FROM prospects WHERE id = ?", (r["prospect_id"],))[0][0] == "A3"


def _person(client, **extra):
    _seed(client.db_path)
    body = {"name": "Laura Gómez", "phone": "300 111 2233", "avatar": "A1", **extra}
    return client.post("/api/interviews/contact", json=body).json()["prospect_id"]


def test_accepted_books_the_meeting_and_counts_everywhere(client):
    pid = _person(client)
    assert client.post(f"/api/prospects/{pid}/contact-log", json={"channel": "call", "outcome": "accepted", "note": "Jueves 4 pm"}).json()["success"]
    assert _sql(client.db_path, "SELECT stage FROM prospects WHERE id = ?", (pid,))[0][0] == "meeting_booked"
    assert _sql(client.db_path, "SELECT COUNT(*) FROM meetings WHERE prospect_id = ?", (pid,))[0][0] == 1
    a1 = client.get("/api/interviews").json()["avatars"][0]
    assert (a1["people"], a1["contacted"], a1["replied"], a1["booked"]) == (1, 1, 1, 1)
    record = client.get(f"/api/prospects/{pid}").json()
    assert record["contact_log"][0]["channel"] == "call" and record["person"]["avatar"] == "A1"


def test_declined_stops_the_follow_ups_and_no_reply_changes_nothing(client):
    pid = _person(client)
    client.post(f"/api/prospects/{pid}/contact-log", json={"channel": "whatsapp_personal", "outcome": "no_reply"})
    assert _sql(client.db_path, "SELECT stage FROM prospects WHERE id = ?", (pid,))[0][0] == "new"
    client.post(f"/api/prospects/{pid}/contact-log", json={"channel": "call", "outcome": "declined"})
    assert _sql(client.db_path, "SELECT stage FROM prospects WHERE id = ?", (pid,))[0][0] == "lost"
    a1 = client.get("/api/interviews").json()["avatars"][0]
    assert a1["contacted"] == 1 and a1["declined"] == 1 and a1["booked"] == 0


def test_bad_values_are_refused_and_an_opted_out_person_is_never_booked(client):
    pid = _person(client)
    assert client.post(f"/api/prospects/{pid}/contact-log", json={"channel": "fax", "outcome": "accepted"}).status_code == 400
    assert client.post(f"/api/prospects/{pid}/contact-log", json={"channel": "call", "outcome": "maybe"}).status_code == 400
    assert client.post("/api/prospects/nobody/contact-log", json={"channel": "call", "outcome": "no_reply"}).status_code == 404
    _sql(client.db_path, "UPDATE prospects SET status = 'opted_out' WHERE id = ?", (pid,))
    assert client.post(f"/api/prospects/{pid}/contact-log", json={"channel": "call", "outcome": "accepted"}).status_code == 409


def test_tags_can_be_changed_and_cleared(client):
    pid = _person(client)
    assert client.post(f"/api/prospects/{pid}/tags", json={"avatar": "a4", "referred_by": "Ana"}).json()["success"]
    assert _sql(client.db_path, "SELECT avatar, referred_by FROM prospects WHERE id = ?", (pid,))[0] == ("A4", "Ana")
    client.post(f"/api/prospects/{pid}/tags", json={"avatar": ""})
    assert _sql(client.db_path, "SELECT avatar, referred_by FROM prospects WHERE id = ?", (pid,))[0] == ("", "Ana")
    assert client.post(f"/api/prospects/{pid}/tags", json={}).status_code == 400
    assert client.post("/api/prospects/nobody/tags", json={"avatar": "A1"}).status_code == 404


def test_the_card_stays_hidden_until_someone_has_an_avatar(client):
    _seed(client.db_path)
    assert client.get("/api/interviews").json()["show"] is False
    _person(client)
    assert client.get("/api/interviews").json()["show"] is True


def test_an_email_sent_by_sellbird_counts_as_reached_but_a_draft_does_not(client):
    pid = _person(client)
    _sql(client.db_path, "INSERT INTO outbox (id, prospect_id, to_email, subject, body, status) VALUES ('o1', ?, 'l@example.com', 's', 'b', 'pending_review')", (pid,))
    assert client.get("/api/interviews").json()["avatars"][0]["contacted"] == 0
    _sql(client.db_path, "UPDATE outbox SET status = 'sent' WHERE id = 'o1'")
    assert client.get("/api/interviews").json()["avatars"][0]["contacted"] == 1
