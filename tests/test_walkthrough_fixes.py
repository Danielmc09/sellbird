"""Lo que falló al recorrer los 9 pasos desde cero con una base vacía (PR 53)."""
import json
import subprocess
import sqlite3
from pathlib import Path
from types import SimpleNamespace

WEB = Path(__file__).resolve().parent.parent / "sellbird" / "web"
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


def _node(code: str):
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


def test_why_a_draft_is_translated_piece_by_piece_and_reads_as_a_sentence():
    code = (
        "window={uiLocale:()=>'es-CO',translateText:t=>({'No online booking/scheduling':'Sin reservas o agenda en línea',"
        "'Running Google Ads':'Pauta en Google Ads'}[t]||t)};"
        + _fn("draftWhy") +
        "console.log(JSON.stringify(draftWhy({context:{notes:'No online booking/scheduling: yes; Running Google Ads: no',"
        "contact_title:'Gerente General',company:'Casa Azul'}})))")
    out = _node(code)
    assert out["text"] == "Sin reservas o agenda en línea: sí · Pauta en Google Ads: no"
    assert out["role"] == "Gerente General en Casa Azul"


def test_why_a_draft_stays_english_in_english():
    code = ("window={uiLocale:()=>'en-US'};" + _fn("draftWhy") +
            "console.log(JSON.stringify(draftWhy({context:{notes:'Running Google Ads: no',contact_title:'CEO',company:'Acme'}})))")
    out = _node(code)
    assert out["text"] == "Running Google Ads: no" and out["role"] == "CEO at Acme"


def test_the_test_search_never_asks_apify_for_more_than_its_cap():
    run = _fn("journeyRunTest")
    assert "TEST_CAP_USD" in APP
    assert "nothingPicked" in run and "slice(0, 1)" in run      # nothing picked: only the first main city
    assert "cost > TEST_CAP_USD" in run                          # a pick that costs too much is refused up front
    assert "exceeds the .*cap" in _fn("apifyWhy")                # and the server's English cap error is explained in Spanish


def test_a_failed_mailbox_test_is_not_wiped_by_the_redraw_and_keeps_the_address_retryable():
    conn = _fn("journeyMailConnect")
    assert "_jnMailResult" in conn and "_jnMailResult" in _fn("journeyMailInit")
    # the signing address is only saved once the test passed
    assert conn.index("if (r.test_ok)") < conn.index("section: 'persona'")


def test_the_single_draft_button_has_a_spanish_label():
    assert '"Approve it": "Aprobarlo"' in (WEB / "i18n-es-4.js").read_text(encoding="utf-8")


def test_cli_register_csv_follows_the_panel_language(tmp_path, monkeypatch):
    import asyncio
    import sellbird.config as sellbird_config
    import sellbird.state as sellbird_state
    from sellbird.cli import cmd_companies
    from sellbird.state import StateManager

    db = tmp_path / "sellbird.db"
    asyncio.run(StateManager(db_path=str(db)).init_db())
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO companies (id, name, domain, industry, location) "
                  "VALUES ('c1', 'Casa Azul', 'casaazul.example.com', 'inmobiliaria', 'Bogotá')")
    monkeypatch.setattr(sellbird_state, "DB_PATH", db)
    monkeypatch.setattr(sellbird_config, "load_config", lambda *a, **k: SimpleNamespace(
        icp=SimpleNamespace(industries=["inmobiliaria"], titles=[], hiring_signals=[]),
        compliance=SimpleNamespace(do_not_contact=[]), writer=SimpleNamespace(language="es")))
    out = tmp_path / "registro.csv"
    cmd_companies(SimpleNamespace(out=str(out)))
    first = out.read_text(encoding="utf-8-sig").splitlines()[0]
    assert first.startswith("empresa,sitio_web") and "estado" in first
