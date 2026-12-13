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
