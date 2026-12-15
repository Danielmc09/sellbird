"""First contact by WhatsApp is prepared for a person to send; Sellbird sends nothing."""

import asyncio
import sqlite3

import yaml
from pathlib import Path

from sellbird import wa_manual
from sellbird.config import SellbirdConfig
from sellbird.state import StateManager
from tests.test_dashboard_signals import client  # noqa: F401  (fixture)

REPO = Path(__file__).resolve().parent.parent


def _sql(db, query, params=()):
    with sqlite3.connect(db) as conn:
        conn.execute(query, params)
        conn.commit()


def _cfg(formality="usted", language="es"):
    data = yaml.safe_load((REPO / "sellbird.yaml").read_text(encoding="utf-8"))
    data["writer"] = {**(data.get("writer") or {}), "language": language, "formality": formality}
    return SellbirdConfig(**data)


def _seed(db, phone="+573001112233", status="new"):
    asyncio.run(StateManager(str(db)).init_db())
    _sql(db, "INSERT INTO prospects (id, first_name, email, email_status, status, phone) "
             "VALUES ('p1', 'Iris', 'i@example.com', 'verified', ?, ?)", (status, phone))


def test_the_draft_is_short_says_who_writes_and_how_to_stop():
    text = wa_manual.draft(_cfg(), "Iris")
    assert text.startswith("Hola Iris, le escribo") and "Google Maps" in text
    assert "no vuelvo a hacerlo" in text and len(text) <= wa_manual.MAX_DRAFT
    assert "te escribo" in wa_manual.draft(_cfg("tu"), "Iris")
    assert "decímelo" in wa_manual.draft(_cfg("vos"), "Iris")
    assert wa_manual.draft(_cfg(language="en"), "Iris").startswith("Hi Iris")


def test_the_link_holds_only_digits_and_the_encoded_text():
    assert wa_manual.link("+57 300 111 2233", "Hola, ¿qué tal?") == \
        "https://wa.me/573001112233?text=Hola%2C%20%C2%BFqu%C3%A9%20tal%3F"
    assert wa_manual.link("", "x") == "" and wa_manual.mask("+573001112233") == "…2233"


def test_a_person_with_a_mobile_gets_a_draft_and_a_link(client):
    _seed(client.db_path)
    data = client.get("/api/prospects/p1/whatsapp").json()
    assert data["number"] == "+573001112233" and data["blocked"] == ""
    assert data["link"].startswith("https://wa.me/573001112233?text=") and data["draft"]
    assert client.get("/api/prospects/nobody/whatsapp").status_code == 404


def test_marking_it_sent_keeps_a_masked_line_and_sends_nothing(client):
    _seed(client.db_path)
    assert client.post("/api/prospects/p1/whatsapp/sent").json()["success"] is True
    sent = client.get("/api/prospects/p1/whatsapp").json()["sent"]
    assert len(sent) == 1 and sent[0]["to"] == "…2233" and "573001112233" not in str(sent)


def test_nobody_blocked_or_opted_out_gets_a_link(client):
    _seed(client.db_path, status="opted_out")
    data = client.get("/api/prospects/p1/whatsapp").json()
    assert data["blocked"] and data["link"] == ""
    assert client.post("/api/prospects/p1/whatsapp/sent").status_code == 409


def test_a_blocked_number_gets_no_link(client):
    _seed(client.db_path)
    _sql(client.db_path, "INSERT INTO phone_blocks (phone, reason, source, created_at) "
                         "VALUES ('+573001112233', 'opted_out', 'x', '2026-01-01')")
    data = client.get("/api/prospects/p1/whatsapp").json()
    assert "no ser contactada" in data["blocked"] and data["link"] == ""


def test_someone_without_a_number_has_no_link(client):
    _seed(client.db_path, phone="")
    data = client.get("/api/prospects/p1/whatsapp").json()
    assert data["number"] == "" and data["link"] == ""
    assert client.post("/api/prospects/p1/whatsapp/sent").status_code == 409


def test_the_pitch_ends_in_a_full_stop_before_the_question():
    cfg = _cfg()
    cfg.product.description = "Un agente de WhatsApp para inmobiliarias"
    assert "inmobiliarias. ¿Le cuento" in wa_manual.draft(cfg, "Iris")


def test_the_template_product_text_never_reaches_the_message():
    cfg = _cfg()
    assert "Describe what" in cfg.product.description  # the template's own sample
    text = wa_manual.draft(cfg, "Iris")
    assert "Describe" not in text and "Google Maps" in text and text.endswith("no vuelvo a hacerlo.")
    cfg.product.description = "Un agente de IA por WhatsApp para inmobiliarias y pymes."
    assert "agente de IA por WhatsApp" in wa_manual.draft(cfg, "Iris")


def test_the_person_card_says_when_the_product_description_is_missing(client):
    _seed(client.db_path)
    assert client.get("/api/prospects/p1/whatsapp").json()["product_missing"] is True


def test_a_person_added_by_hand_is_not_told_we_found_them_on_google_maps():
    assert "Google Maps" in wa_manual.draft(_cfg(), "Iris")
    assert "Google Maps" not in wa_manual.draft(_cfg(), "Iris", maps=False)
    assert "other" in wa_manual.HAND_ADDED and "referral" in wa_manual.HAND_ADDED
