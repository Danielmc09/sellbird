"""SPEC 09: a grade rests only on collected evidence, each reason with its source."""
import asyncio

from sellbird.config import load_config
from sellbird.grading import build_evidence, grade_company, load_inputs, validate
from sellbird.register import sqlite_query
from sellbird.state import StateManager

EVID = [
    {"id": "E1", "field": "Sector", "value": "inmobiliaria", "source": "apify", "when": "", "confidence": None},
    {"id": "E2", "field": "Reseñas", "value": "4.6 con 120 reseñas", "source": "maps", "when": "", "confidence": 1},
    {"id": "E3", "field": "Persona", "value": "Ana Ejemplo · Gerente", "source": "sitio", "when": "", "confidence": 1},
]


def ok(**kw):
    base = {"score": 70, "reasons": [{"text": "Es una inmobiliaria.", "sources": ["E1"]}], "missing": []}
    base.update(kw)
    return base


def test_valid_answer_passes():
    g, why = validate(ok(), EVID)
    assert g and g["score"] == 70 and not why


def test_reason_without_source_is_rejected():
    assert validate(ok(reasons=[{"text": "Parece buena.", "sources": []}]), EVID)[0] is None
    assert validate(ok(reasons=[{"text": "Parece buena."}]), EVID)[0] is None


def test_reason_citing_missing_evidence_is_rejected():
    g, why = validate(ok(reasons=[{"text": "Bien.", "sources": ["E9"]}]), EVID)
    assert g is None and "no existe" in why


def test_invented_figure_is_rejected_but_a_real_one_passes():
    bad = ok(reasons=[{"text": "Tiene 300 reseñas.", "sources": ["E2"]}])
    assert validate(bad, EVID)[0] is None
    good = ok(reasons=[{"text": "Tiene 120 reseñas.", "sources": ["E2"]}])
    assert validate(good, EVID)[0]


def test_garbage_is_rejected():
    for bad in (None, [], {"score": "x"}, {"score": 5, "reasons": []}):
        assert validate(bad, EVID)[0] is None


class FakeBrain:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), 0

    async def think_json(self, *a, **k):
        self.calls += 1
        return self.answers.pop(0) if self.answers else None


def test_grade_company_keeps_evidence_and_never_invents(tmp_path):
    asyncio.run(_grade(tmp_path))


async def _grade(tmp_path):
    db = tmp_path / "t.db"
    s = StateManager(str(db))
    await s.init_db()
    async with s._connect() as c:
        await c.execute("INSERT INTO companies (id, name, domain, industry, location, source) "
                        "VALUES ('c1','Casa Ejemplo','example.com','inmobiliaria','Bogotá','apify')")
        await c.commit()
    q = sqlite_query(db)
    cfg = load_config()
    async with s._connect() as c:
        await c.execute("INSERT INTO companies (id, name) VALUES ('c0','Sin datos')")
        await c.commit()
    # too little data: no model call at all
    brain = FakeBrain([])
    r = await grade_company(brain, s, q, cfg, "c0")
    assert r["ok"] is False and brain.calls == 0
    ev = build_evidence(*(await load_inputs(q, "c1")))
    assert all(e["source"] for e in ev)
    # a model that cites nothing twice stays ungraded
    brain = FakeBrain([ok(reasons=[{"text": "Me parece buena.", "sources": []}])] * 2)
    r = await grade_company(brain, s, q, cfg, "c1")
    assert r["ok"] is False and brain.calls <= 2
    rows = await q("SELECT status, score FROM company_grades WHERE company_id='c1' ORDER BY rowid DESC")
    assert rows[0]["status"] == "sin_calificar" and rows[0]["score"] is None
    # a grounded answer is saved with the evidence used
    brain = FakeBrain([ok(reasons=[{"text": "Es una inmobiliaria en Bogotá.", "sources": ["E1", "E2"]}])])
    r = await grade_company(brain, s, q, cfg, "c1")
    rows = await q("SELECT status, score, evidence_json FROM company_grades ORDER BY rowid DESC")
    assert r["ok"] and rows[0]["status"] == "ok" and "E1" in rows[0]["evidence_json"]


# ── The panel's side ──
import asyncio as _asyncio  # noqa: E402
import time  # noqa: E402

from tests.test_dashboard_signals import client  # noqa: E402,F401  (fixture)


def _seed(client):
    async def go():
        s = StateManager(str(client.db_path))
        await s.init_db()
        async with s._connect() as c:
            await c.execute("INSERT INTO companies (id, name, domain, industry, location, source) "
                            "VALUES ('c1','Casa Ejemplo','example.com','inmobiliaria','Bogotá','apify')")
            await c.commit()
    _asyncio.run(go())


def test_estimate_run_and_profile(client, monkeypatch):
    import sellbird.dashboard as dash
    _seed(client)
    assert client.get("/api/grading/estimate").json()["pending"] == 1
    cfg = load_config()
    brain = FakeBrain([ok(reasons=[{"text": "Es una inmobiliaria.", "sources": ["E1"]}])])

    async def fake():
        return brain, StateManager(str(client.db_path)), cfg
    monkeypatch.setattr(dash, "_offer_brain", fake)
    r = client.post("/api/grading/run", json={}).json()
    assert r["ok"] and r["total"] == 1
    for _ in range(50):
        st = client.get("/api/grading/status").json()
        if not st["running"]:
            break
        time.sleep(0.1)
    assert st["ok"] == 1 and st["failed"] == 0
    prof = client.get("/api/companies/c1/profile").json()
    assert prof["grade"]["score"] == 70 and prof["grade"]["reasons"][0]["sources"] == ["E1"]
    assert client.get("/api/grading/estimate").json()["pending"] == 0
    assert client.get("/api/companies").json()[0]["grade_score"] == 70


def test_scoring_keeps_the_people_it_sets_aside(tmp_path):
    """A contact scoring under 30 is no longer dropped without a trace."""
    from types import SimpleNamespace

    from sellbird.agents.scout import Scout
    from sellbird.models.prospect import Prospect

    async def go():
        s = StateManager(str(tmp_path / "t.db"))
        await s.init_db()
        scout = Scout.__new__(Scout)
        scout.brain = FakeBrain([[{"index": 1, "score": 10, "personalization": "x"}]])
        scout.state = s
        scout.config = SimpleNamespace(
            product=SimpleNamespace(description="D"),
            icp=SimpleNamespace(industries=["x"], titles=["y"], company_size="z"))
        kept = await scout._score_contacts([Prospect(first_name="Al", last_name="Ejemplo", title="Pasante",
                                                      company="Co Ejemplo", company_id="c9")])
        rows = await sqlite_query(tmp_path / "t.db")("SELECT name, score, reason FROM discarded_contacts")
        return kept, rows
    kept, rows = _asyncio.run(go())
    assert kept == [] and rows[0]["name"] == "Al Ejemplo" and rows[0]["score"] == 10 and "30" in rows[0]["reason"]


def test_enrichment_plan_counts_what_is_missing(client):
    _seed(client)
    plan = client.get("/api/enrichment/plan").json()
    assert plan["incomplete"] == 1 and plan["steps"]["person"] == 1
    assert plan["estimated_usd"] == 0.0 and plan["free"]["brave"]["left"] >= 0


def test_icp_template_only_fills_the_form():
    """A template fills the two fields and changes nothing until Save."""
    import pathlib
    src = (pathlib.Path(__file__).resolve().parent.parent / "sellbird" / "web" / "app.js").read_text()
    assert "applyIcpTemplate" in src and "ICP_TEMPLATES" in src
    assert src.count("label: '") >= 6
    assert "saveCompanySection('icp')" in src


def test_plan_says_when_the_company_name_is_missing(client, monkeypatch):
    """Enrich must not die on 'your company has no name': the plan tells the panel to ask for it."""
    import sellbird.config as config_mod
    real = config_mod.load_config()
    real.persona.company = "Your Company"
    monkeypatch.setattr(config_mod, "load_config", lambda *a, **k: real)
    assert client.get("/api/enrichment/plan").json()["needs_company"] is True
    real.persona.company = "Casa Ejemplo SAS"
    assert client.get("/api/enrichment/plan").json()["needs_company"] is False
    import sellbird.dashboard as dash
    assert dash._company_named(real) and not dash._company_named(type("C", (), {"persona": None})())


# ── A model outage is not a verdict on the company ──
class DeadBrain:
    """think_json -> None with an empty reply, like a logged-out CLI."""
    def __init__(self, failure="", empty=True):
        self.last_failure, self.last_reply_empty, self.calls = failure, empty, 0

    async def think_json(self, *a, **k):
        self.calls += 1
        return None


def test_model_outage_is_reported_and_stores_no_grade(tmp_path):
    asyncio.run(_outage(tmp_path))


async def _outage(tmp_path):
    db = tmp_path / "o.db"
    s = StateManager(str(db))
    await s.init_db()
    async with s._connect() as c:
        await c.execute("INSERT INTO companies (id, name, domain, industry, location, source) "
                        "VALUES ('c1','Casa Ejemplo','example.com','inmobiliaria','Bogotá','apify')")
        await c.commit()
    q, cfg = sqlite_query(db), load_config()
    brain = DeadBrain("Claude no tiene la sesión iniciada en este contenedor (not logged in)")
    r = await grade_company(brain, s, q, cfg, "c1")
    assert r["ok"] is False and r["model_error"] and "El modelo no respondió" in r["message"]
    assert "claude" in r["message"] and brain.calls == 1  # login faults don't burn the retry
    assert not await q("SELECT 1 FROM company_grades")  # stays pending, retryable
    # a reply that is not JSON says so, and is also not stored as a grade
    r = await grade_company(DeadBrain("", empty=False), s, q, cfg, "c1")
    assert r["model_error"] and "JSON" in r["message"]
    # a timeout is described as such
    r = await grade_company(DeadBrain("el modelo tardó demasiado y se canceló"), s, q, cfg, "c1")
    assert "tardó" in r["message"]


def test_brain_records_why_it_gave_no_reply(tmp_path, monkeypatch):
    from sellbird import claude_runtime
    from sellbird.brain import Brain

    async def go():
        s = StateManager(str(tmp_path / "b.db"))
        await s.init_db()
        b = Brain(s)

        def boom(env=None):
            raise claude_runtime.ClaudeRuntimeError("Claude CLI not found on PATH.")
        monkeypatch.setattr(claude_runtime, "check_cli", boom)
        assert await b.think("hola") == ""
        assert "no está listo" in b.last_failure
    asyncio.run(go())
