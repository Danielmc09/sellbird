"""«Enviar mensaje» es una ventana enfocada con pasos, Atrás y Cerrar (SPEC 15)."""
import socket
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

import pytest

from sellbird import dashboard as dash
from tests.test_spanish_coverage import WEB, _seed

APP = (WEB / "app.js").read_text(encoding="utf-8")
HTML = (WEB / "index.html").read_text(encoding="utf-8")


def test_the_assistant_lives_in_a_modal_dialog_not_in_the_person_page():
    assert '<dialog id="send-dialog"' in HTML
    person = APP[APP.index("function personHtml("):APP.index("let _pOpen")]
    assert "send-flow" not in person and "sendFlowHtml" not in person
    assert "showModal()" in APP[APP.index("function sfRedraw"):APP.index("function sfAfterRender")]
    for text in ("Paso ' + step + ' de 3", "← Atrás", "Cerrar ✕", "Sin número no hay WhatsApp", "Buscarlo con Enriquecer"):
        assert text in APP, text


@pytest.fixture(scope="module")
def panel():
    sync = pytest.importorskip("playwright.sync_api")
    import uvicorn
    mp = pytest.MonkeyPatch()
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "sellbird.db"
        mp.setattr(dash, "DB_PATH", db)
        mp.setattr(dash, "WEB_DIR", WEB)
        dash.token_store.configure(Path(tmp) / "data" / "dashboard-token")
        _seed(db)
        with sqlite3.connect(db) as c:   # nobody has a phone, and the address is a guess
            c.execute("INSERT INTO prospects (id,company_id,first_name,last_name,title,email,email_status,status,created_at) "
                      "VALUES ('p9','c1','','','Correo general','hola@ejemplo.example.com','guess','new',CURRENT_TIMESTAMP)")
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


def test_send_message_dialog_in_the_real_panel(panel):
    browser, make_url = panel
    page = browser.new_page(viewport={"width": 1300, "height": 900})
    page.add_init_script("localStorage.setItem('sellbird-guide-later','1')")
    page.goto(make_url())
    page.wait_for_function("window.hasSpanish && document.querySelector('.section')", timeout=15000)
    page.evaluate("openPerson('p9')")
    page.wait_for_selector("#person-body .person-head", timeout=10000)
    dlg = page.locator("#send-dialog")
    assert not dlg.evaluate("d => d.open")
    page.evaluate("sfOpen()")
    assert dlg.evaluate("d => d.open && d.matches(':modal')")
    text = dlg.inner_text()
    assert "Paso 1 de 3" in text and "¿A quién le escribes?" in text and "Cerrar" in text
    assert "Sin verificar" in text and "Sin número no hay WhatsApp" in text   # empty states explain themselves
    assert dlg.locator(".modal-foot .btn-primary").count() == 1              # one main button
    page.evaluate("sfGo(2)")
    text = dlg.inner_text()
    assert "Paso 2 de 3" in text and "← Atrás" in text and "No tiene número de WhatsApp." in text
    assert dlg.locator(".sf-choice.off").count() == 1 and dlg.locator("button.sf-choice").count() == 1
    dlg.get_by_role("button", name="← Atrás").click()
    assert "Paso 1 de 3" in dlg.inner_text()
    page.keyboard.press("Escape")
    assert not dlg.evaluate("d => d.open")
    page.wait_for_function("() => _sf === null")
    page.evaluate("sfOpen()")
    dlg.get_by_role("button", name="Cerrar").click()
    assert not dlg.evaluate("d => d.open")
    page.close()
