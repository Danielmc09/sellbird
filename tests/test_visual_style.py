"""Every screen uses the same look (sidebar, grouped cards, segmented tabs, one blue).

Opens each screen in SCREENS in a real browser and checks the computed style, so a screen
that slips back to the old look (round shadowed cards, underlined tabs, a floating dock
on a wide frame) fails here. Uses the same fixture and server as the Spanish test.
"""
import re

import pytest

pw = pytest.importorskip("playwright.sync_api")
from tests.test_spanish_coverage import panel  # noqa: E402,F401  (fixture)

CHECK = """() => {
  const bad = []; let seen = 0;
  const px = v => parseFloat(v) || 0;
  const vis = e => e.offsetParent !== null && e.getBoundingClientRect().width > 0;
  const nav = document.querySelector('.navlist');
  const ns = getComputedStyle(nav);
  if (ns.position !== 'sticky' || nav.getBoundingClientRect().width > 300) bad.push('sidebar');
  if (!/apple-system|SF Pro|system-ui/.test(getComputedStyle(document.body).fontFamily)) bad.push('font');
  document.querySelectorAll('.card, .table-card, .notice').forEach(e => {
    if (!vis(e)) return;
    seen++;
    const s = getComputedStyle(e);
    if (px(s.borderTopLeftRadius) !== 12) bad.push('card radius ' + e.className);
    if (s.boxShadow !== 'none') bad.push('card shadow ' + e.className);
  });
  document.querySelectorAll('.pills').forEach(e => {
    if (!vis(e)) return;
    if (px(getComputedStyle(e).borderTopLeftRadius) !== 9) bad.push('segmented tabs');
  });
  document.querySelectorAll('.subhead').forEach(e => {
    if (vis(e) && getComputedStyle(e).backgroundColor !== 'rgba(0, 0, 0, 0)') bad.push('subhead box');
  });
  return {bad, seen};
}"""


def test_every_screen_has_the_new_look(panel):  # noqa: F811
    browser, make_url = panel
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(make_url())
    page.wait_for_timeout(1500)
    screens = page.evaluate("Object.keys(SCREENS)")
    assert len(screens) >= 30, "the screen table shrank; update this test on purpose"
    failures, seen = {}, 0
    for name in screens:
        try:
            page.evaluate(f"goTab('{name}')")
        except Exception:
            continue
        page.wait_for_timeout(250)
        got = page.evaluate(CHECK)
        seen += got["seen"]
        if got["bad"]:
            failures[name] = sorted(set(got["bad"]))
    page.close()
    assert not failures, failures
    assert seen >= 25, f"only {seen} cards were checked; the test is not looking at the screens"


def test_modals_use_the_new_look():
    css = open("sellbird/web/app.css", encoding="utf-8").read()
    assert re.search(r"dialog\.modal\{border-radius:14px", css)
    assert "@container app (min-width: 761px)" in css  # the sidebar gives way in a narrow panel


TODO_ITEMS = ("[{prospect_id:'a',name:'Sin nombre',title:'',company:'',channel:'whatsapp',action:'Primer contacto',"
              "why:'Aún no lo has contactado y no hay correo verificado'},"
              "{prospect_id:'b',name:'Buzón general. DRELOI NMOBILIARIA',title:'Gerente',company:'X',channel:'call',"
              "action:'Llamar',why:'Sin respuesta al correo hace 5 días'}]")


@pytest.mark.parametrize("width", [1440, 760, 420])
def test_hoy_te_toca_rows_do_not_break(panel, width):  # noqa: F811
    browser, make_url = panel
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.goto(make_url())
    page.wait_for_timeout(1500)
    page.evaluate(f"""async () => {{
      goTab('today');
      const real = window.api;
      window.api = async (u, o) => u === '/api/today/todo' ? {{items: {TODO_ITEMS}}} : real(u, o);
      await loadTodayTodo();
    }}""")
    got = page.evaluate("""() => {
      const out = [];
      document.querySelectorAll('#today-todo .todo-row').forEach(r => {
        const box = r.getBoundingClientRect();
        const who = r.querySelector('.cell-main').getBoundingClientRect();
        out.push({rowH: box.height, whoW: who.width, whoH: who.height,
                  clipped: [...r.querySelectorAll('button')].some(b => b.getBoundingClientRect().right > box.right + 1)});
      });
      return out;
    }""")
    page.evaluate("""() => { const c = document.getElementById('today-todo'); c.style.cssText = 'position:fixed;inset:0 auto auto 0;width:100%;z-index:99999;background:#fff'; }""")
    page.screenshot(path=f"/tmp/todo-{width}.png", clip={"x": 0, "y": 0, "width": width, "height": 300})
    page.close()
    assert len(got) == 2
    for g in got:
        assert g["whoW"] >= 120 and g["whoH"] < 60, g
        assert not g["clipped"], g
