"""Suggest with AI: proposals rest on collected data, each with its source; nothing is saved."""
import asyncio
import sqlite3
import time

from sellbird import dashboard as dash
from sellbird.config import AvatarConfig, load_config
from sellbird.state import StateManager
from sellbird.suggest import validate
from tests.test_dashboard_signals import client  # noqa: F401  (fixture)

EVID = [
    {"id": "E1", "field": "Sector", "value": "inmobiliaria", "source": "apify", "when": "", "confidence": None},
    {"id": "E2", "field": "Reseñas", "value": "4.6 con 120 reseñas", "source": "maps", "when": "", "confidence": None},
    {"id": "E3", "field": "Respuesta recibida", "value": "intención: interested", "source": "conversación", "when": "", "confidence": None},
]
KW = dict(avatars=[{"id": "A1", "text": "Dueño de inmobiliaria"}], current_stage="new", can_whatsapp=True,
          stop_line="Si prefiere que no le escriba más, dígamelo y no vuelvo a hacerlo.")


def test_valid_proposals_pass_and_the_stop_line_is_added():
    out = validate({"stage": {"value": "talking", "sources": ["E3"]},
                    "next_step": {"text": "Llamar esta semana.", "sources": ["E3"]},
                    "avatar": {"value": "A1", "sources": ["E1"]},
                    "channel": {"value": "call", "sources": ["E3"]},
                    "whatsapp": {"text": "Hola, ¿le cuento en un minuto?", "sources": ["E1"]}}, EVID, **KW)
    assert out["stage"]["value"] == "talking" and out["avatar"]["value"] == "A1"
    assert out["whatsapp"]["value"].endswith("no vuelvo a hacerlo.")
    assert out["notes"]["empty"].startswith("sin datos")


def test_uncited_invented_or_disallowed_proposals_are_dropped():
    out = validate({"stage": {"value": "meeting_booked", "sources": ["E3"]},
                    "next_step": {"text": "Llamar.", "sources": []},
                    "notes": {"text": "Tiene 300 reseñas.", "sources": ["E2"]},
                    "avatar": {"value": "A9", "sources": ["E1"]},
                    "channel": {"value": "telepatía", "sources": ["E1"]},
                    "whatsapp": {"text": "Mire https://x.example.com", "sources": ["E1"]}}, EVID, **KW)
    assert all("empty" in v for v in out.values())


def test_avatar_is_left_out_when_none_are_defined_and_whatsapp_when_blocked():
    out = validate({"avatar": {"value": "A1", "sources": ["E1"]}, "whatsapp": {"text": "Hola", "sources": ["E1"]}},
                   EVID, **{**KW, "avatars": [], "can_whatsapp": False})
    assert "avatar" not in out and "empty" in out["whatsapp"]


class FakeBrain:
    def __init__(self, answer, fail=""):
        self.answer, self.fail, self.calls = answer, fail, 0
        self.last_reply_empty, self.last_failure = True, fail

    async def think_json(self, *a, **k):
        self.calls += 1
        return None if self.fail else self.answer


def _seed(client):
    async def go():
        s = StateManager(str(client.db_path))
        await s.init_db()
    asyncio.run(go())
    c = sqlite3.connect(client.db_path)
    c.execute("INSERT INTO companies (id,name,domain,industry,location,source,description) VALUES "
              "('c1','Casa Ejemplo','ej.example.com','inmobiliaria','Bogotá','apify','Agencia con 120 reseñas')")
    c.execute("INSERT INTO prospects (id,company_id,first_name,email,email_status,status,phone) VALUES "
              "('p1','c1','Iris','i@ej.example.com','verified','new','+573001112233')")
    c.commit()
    c.close()


def _patch(monkeypatch, client, brain, cfg):
    async def fake():
        return brain, StateManager(str(client.db_path)), cfg
    monkeypatch.setattr(dash, "_offer_brain", fake)


def test_endpoint_returns_proposals_with_sources_and_saves_nothing(client, monkeypatch):
    _seed(client)
    cfg = load_config()
    cfg.product.description = "Un agente de IA por WhatsApp para inmobiliarias y pymes."
    cfg.interviews.avatars = [AvatarConfig(id="A1", name="Dueño", description="Dueño de inmobiliaria pequeña")]
    brain = FakeBrain({"next_step": {"text": "Escribirle por WhatsApp.", "sources": ["E1"]},
                       "avatar": {"value": "A1", "sources": ["E1"]},
                       "whatsapp": {"text": "Hola Iris, ¿le cuento en un minuto?", "sources": ["E1"]}})
    _patch(monkeypatch, client, brain, cfg)
    r = client.post("/api/prospects/p1/suggest")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["fields"]["next_step"]["sources"] and d["fields"]["avatar"]["value"] == "A1"
    assert d["fields"]["whatsapp"]["value"].endswith("no vuelvo a hacerlo.")
    assert d["fields"]["stage"].get("empty") and d["evidence"]
    row = sqlite3.connect(client.db_path).execute("SELECT next_step, deal_notes, avatar FROM prospects WHERE id='p1'").fetchone()
    assert not any(row)  # nothing was saved


def test_no_whatsapp_proposal_without_a_product_description(client, monkeypatch):
    _seed(client)
    brain = FakeBrain({"whatsapp": {"text": "Hola", "sources": ["E1"]}})
    _patch(monkeypatch, client, brain, load_config())
    d = client.post("/api/prospects/p1/suggest").json()
    assert "empty" in d["fields"]["whatsapp"]


def test_a_dead_model_shows_its_cause(client, monkeypatch):
    _seed(client)
    brain = FakeBrain(None, fail="Claude no tiene la sesión iniciada en este contenedor (not logged in)")
    _patch(monkeypatch, client, brain, load_config())
    r = client.post("/api/prospects/p1/suggest")
    assert r.status_code == 502 and "sesión" in r.json()["message"] and brain.calls == 1


def test_unknown_person_is_a_404(client, monkeypatch):
    _seed(client)
    _patch(monkeypatch, client, FakeBrain({}), load_config())
    assert client.post("/api/prospects/nope/suggest").status_code == 404
