"""Cada vista del panel funciona como debe (SPEC 16).

Abre el panel real en un navegador, con datos ficticios y también vacío, y comprueba por vista:
carga sin errores ni esqueletos colgados, tiene título, las pantallas hijas tienen «Volver a …»
que sí vuelve, el menú siempre navega al inicio de su lugar, no queda inglés mezclado dentro de
frases en español, y los estados vacíos ofrecen un botón que lleva al siguiente paso.
"""
import asyncio
import contextlib
import re
import socket
import tempfile
import threading
import time
from pathlib import Path

import pytest

from sellbird import dashboard as dash
from sellbird.state import StateManager
from tests.test_spanish_coverage import FIXTURE_TEXT, WEB, _allowed, _seed

PLACES = ["today", "find", "outbound", "inbound", "people", "numbers", "setup"]


@contextlib.contextmanager
def _serve(seeded: bool):
    sync = pytest.importorskip("playwright.sync_api")
    import uvicorn
    mp = pytest.MonkeyPatch()
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "sellbird.db"
        mp.setattr(dash, "DB_PATH", db)
        mp.setattr(dash, "WEB_DIR", WEB)
        dash.token_store.configure(Path(tmp) / "data" / "dashboard-token")
        if seeded:
            _seed(db)
        else:
            asyncio.run(StateManager(db_path=str(db)).init_db())
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(dash.app, host="127.0.0.1", port=port, log_level="error"))
        threading.Thread(target=server.run, daemon=True).start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        with sync.sync_playwright() as p:
            try:
                try:
                    browser = p.chromium.launch()
                except Exception:
                    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--no-sandbox"])
            except Exception:
                server.should_exit = True
                mp.undo()
                pytest.skip("Playwright has no Chromium here")
            yield browser, (lambda: dash.dashboard_url("127.0.0.1", port))
            browser.close()
        server.should_exit = True
    mp.undo()


# El panel lee una sola base a la vez: los paneles con datos y vacío nunca viven juntos.
@pytest.fixture
def panel():
    with _serve(True) as served:
        yield served


@pytest.fixture
def empty_panel():
    with _serve(False) as served:
        yield served


def _open(browser, make_url, width=1300):
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('sellbird-guide-later','1')")
    page.goto(make_url())
    page.wait_for_function("window.hasSpanish && document.querySelector('.section')", timeout=20000)
    return page, errors


def _go(page, sid):
    if sid == "person":
        page.evaluate("openPerson('p1')")
    elif sid == "stat":
        page.evaluate("_statKey = 'found'; showTab('stat')")
    else:
        page.evaluate(f"showTab('{sid}')")
    page.wait_for_timeout(900)


def test_every_view_loads_with_a_title_and_no_errors(panel):
    browser, make_url = panel
    page, errors = _open(browser, make_url)
    screens = page.evaluate("Object.keys(SCREENS)")
    assert len(screens) >= 30
    problems = []
    for sid in screens:
        errors.clear()
        _go(page, sid)
        info = page.evaluate("""(sid) => {
          const sec = document.getElementById(sid), vis = e => e && e.offsetParent !== null;
          return {active: sec.classList.contains('active'), h1: !!(sec.querySelector('h1') && sec.querySelector('h1').textContent.trim()),
                  skel: [...sec.querySelectorAll('.skel')].filter(vis).length, text: sec.innerText.trim().length,
                  unnamed: [...sec.querySelectorAll('button')].filter(b => vis(b) && !b.textContent.trim() && !b.getAttribute('aria-label') && !b.title).length,
                  overflow: document.documentElement.scrollWidth > innerWidth + 2}
        }""", sid)
        if not info["active"] or not info["h1"] or info["skel"] or info["text"] < 80 or info["unnamed"] or info["overflow"] or errors:
            problems.append((sid, info, list(errors)))
    page.close()
    assert not problems, problems


def test_every_child_view_has_a_back_button_that_goes_back(panel):
    browser, make_url = panel
    page, _ = _open(browser, make_url)
    children = page.evaluate("Object.keys(SCREENS).filter(k => SCREENS[k].parent && k !== 'person')")
    assert "suite" in children and "log" in children and "mentionsetup" in children
    bad = []
    for sid in children:
        _go(page, sid)
        back = page.locator("#screen-nav .back:not(.guide-help)")
        label = back.first.inner_text().strip() if back.count() else ""
        if not label.startswith("Volver a "):
            bad.append((sid, label))
            continue
        back.first.click()
        page.wait_for_timeout(200)
        want = page.evaluate(f"SCREENS['{sid}'].parent")
        if page.evaluate("currentTab") != want:
            bad.append((sid, "no vuelve a " + want))
    page.close()
    assert not bad, bad


def test_the_menu_always_goes_to_the_start_of_its_place(panel):
    browser, make_url = panel
    page, _ = _open(browser, make_url)
    screens = page.evaluate("Object.keys(SCREENS)")
    bad = []
    for sid in screens:
        for place in PLACES:
            page.evaluate("openPerson('p1')" if sid == "person" else
                          "_statKey = 'found'; showTab('stat')" if sid == "stat" else f"showTab('{sid}')")
            page.click(f".navitem[data-place={place}]")
            page.wait_for_timeout(60)
            got = page.evaluate("currentTab")
            shown = page.evaluate("(document.querySelector('.section.active') || {}).id")
            came_from_elsewhere = page.evaluate("s => SCREENS[s].place", sid) != place
            start = page.evaluate("p => p === 'today' ? 'today' : _firstOf(p)", place)
            # Pressing the menu where you already are returns to the start; from another place it may
            # return to where that place was last, but never to a page opened from a list.
            ok = shown == got and (got == start or (came_from_elsewhere and not page.evaluate("s => SCREENS[s].parent", got)))
            if not ok:
                bad.append((sid, place, got, start))
    page.close()
    assert not bad, bad[:10]


# Palabras inglesas que no deben quedar sueltas dentro de una frase ya en español.
ENGLISH_BITS = re.compile(r"\b(the|your|you|with|from|sends|created|person|people|characters|waiting|found|wrote|moved)\b", re.I)
SPANISH_HINT = re.compile(r"[áéíóúñ¿¡]|\b(de|el|la|que|para|con|los|las|una|por|tu|se|en|y)\b", re.I)
LEFTOVERS_OK = ("Techstars", "CAN-SPAM", "DMARC", "Browser Rendering", "Do you work in")


def _english_left(browser, make_url) -> dict:
    found: dict = {}
    page, _ = _open(browser, make_url)
    for sid in page.evaluate("Object.keys(SCREENS)"):
        _go(page, sid)
        page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
        texts = page.evaluate("""() => { const out = []; const w = document.createTreeWalker(document.querySelector('.section.active'), NodeFilter.SHOW_TEXT);
          let n; while (n = w.nextNode()) { const e = n.parentElement; if (!e || e.offsetParent === null || ['SCRIPT','STYLE','CODE'].includes(e.tagName)) continue;
          const t = n.textContent.trim(); if (t.length > 3) out.push(t); } return out; }""")
        for t in texts:
            if ENGLISH_BITS.search(t) and SPANISH_HINT.search(t) and not _allowed(t) and t not in FIXTURE_TEXT \
                    and not any(k in t for k in LEFTOVERS_OK):
                found.setdefault(t, []).append(sid)
    page.close()
    return found


def test_no_english_is_left_inside_spanish_sentences():
    found: dict = {}
    for seeded in (True, False):
        with _serve(seeded) as (browser, make_url):
            found.update(_english_left(browser, make_url))
    assert not found, "Inglés mezclado con español:\n" + "\n".join(
        f"  {t[:120]!r} ({', '.join(sorted(set(w)))})" for t, w in found.items())


def test_the_sentences_that_used_to_come_out_half_english_are_whole(panel):
    browser, make_url = panel
    page, _ = _open(browser, make_url)
    cases = {
        "found 1 person and wrote 4 emails in the last day.": "encontró 1 persona y escribió 4 correos en el último día.",
        "found 2 people, wrote 3 emails and sent 1 email you approved in the last day.":
            "encontró 2 personas, escribió 3 correos y envió 1 correo que aprobaste en el último día.",
        "found 1 person and wrote 4 emails in the last day. 2 emails are waiting for your OK.":
            "encontró 1 persona y escribió 4 correos en el último día. 2 correos esperan tu visto bueno.",
        "found just now": "encontrada ahora mismo",
    }
    for en, es in cases.items():
        assert page.evaluate("t => translateText(t)", en) == es, en
    # the connectors between code names, and the counters that used to stay in English
    page.evaluate("showTab('usage')")
    page.wait_for_timeout(600)
    assert page.evaluate("translateText('in')") == "en" and page.evaluate("translateText(', or')") == ", o"
    assert page.evaluate("translateText('12 of 3000 characters')") == "12 de 3000 caracteres"
    page.close()


def test_the_people_list_names_the_company_even_when_only_the_link_is_set(panel):
    browser, make_url = panel
    page, _ = _open(browser, make_url)
    rows = page.evaluate("api('/api/prospects')")
    assert rows and all(r["company"] for r in rows), [r.get("company") for r in rows]
    _go(page, "prospects")
    assert "Inmobiliaria Ejemplo 1" in page.inner_text("#prospects")
    page.close()


def test_a_person_who_does_not_exist_says_so_and_offers_the_way_back(empty_panel):
    browser, make_url = empty_panel
    page, errors = _open(browser, make_url)
    page.evaluate("openPerson('nobody')")
    page.wait_for_selector("#person-body .empty", timeout=10000)
    text = page.inner_text("#person-body")
    assert "No encontramos a esta persona" in text and "no puede conectarse" not in text
    page.get_by_role("button", name="Volver a Personas").click()
    page.wait_for_timeout(300)
    assert page.evaluate("currentTab") == "prospects"
    page.close()


@pytest.mark.parametrize("sid,button", [
    ("companies", "Buscar negocios"), ("prospects", "Buscar negocios"), ("board", "Buscar negocios"),
    ("campaigns", "Ver tu ruta"), ("conversations", "Ir a Esperan por ti"),
])
def test_empty_views_offer_the_next_step(empty_panel, sid, button):
    browser, make_url = empty_panel
    page, _ = _open(browser, make_url)
    _go(page, sid)
    btn = page.locator(f"#{sid} .empty-actions button", has_text=button).first
    assert btn.is_visible(), f"{sid} no ofrece «{button}»"
    btn.click()
    page.wait_for_timeout(300)
    assert page.evaluate("currentTab") != sid
    page.close()


def test_the_views_hold_up_on_a_phone(panel):
    browser, make_url = panel
    page, _ = _open(browser, make_url, width=390)
    bad = []
    for sid in ("today", "discover", "outbox", "conversations", "prospects", "companies", "numbers", "setup", "company", "settings"):
        _go(page, sid)
        if page.evaluate("document.documentElement.scrollWidth > innerWidth + 2"):
            bad.append(sid)
    page.close()
    assert not bad, f"se desbordan en móvil: {bad}"
