"""The location picker in a real browser: Find businesses and the guided step show
the same list and the same count, and both are in Spanish."""

import json
import os
import re

from tests.test_spanish_coverage import panel  # noqa: F401  (fixture)

SHOT = os.environ.get("SELLBIRD_SHOTS", "")


def _open_find(page, url):
    page.add_init_script("localStorage.setItem('sellbird-lang','es'); localStorage.setItem('sellbird-guide-later','1')")
    page.goto(url)
    page.wait_for_function("() => window.hasSpanish && document.querySelector('.section')", timeout=15000)
    page.evaluate("() => showTab('discover')")
    page.wait_for_selector("#mk-country option", state="attached", timeout=10000)


def test_find_businesses_picks_country_department_and_city(panel):
    browser, make_url = panel
    page = browser.new_page(viewport={"width": 1300, "height": 1100})
    _open_find(page, make_url())
    page.select_option("#mk-country", "co")
    assert page.inner_text("#mk-reglabel").strip() == "Departamento"
    # Nothing picked: the main cities.
    page.wait_for_function("() => document.querySelector('#mk-summary').textContent.includes('6 lugares')")
    # One department, then a city of another one: both count.
    page.check("#mk-regions input[value='Antioquia']")
    page.check("#mk-cities input[value='Cali, Valle del Cauca']")
    page.wait_for_function("() => document.querySelector('#mk-summary').textContent.includes('7 lugares')")
    text = page.inner_text("#mk-summary")
    n_searches = int(re.search(r"(\d+) búsquedas", text).group(1))
    assert n_searches == 7 * 4 and "Apify" in text
    places = page.inner_text("#mk-places")
    assert "Medellín, Colombia" in places and "Cali, Colombia" in places
    page.fill("#mk-extra", "La Ceja")
    page.wait_for_function("() => document.querySelector('#mk-summary').textContent.includes('8 lugares')")
    page.fill("#mk-extra", "<script>")
    page.wait_for_function("() => document.querySelector('#mk-summary').classList.contains('loc-bad')")
    assert "no parece un nombre de ciudad" in page.inner_text("#mk-summary")
    if SHOT:
        page.fill("#mk-extra", "La Ceja")
        page.wait_for_function("() => !document.querySelector('#mk-summary').classList.contains('loc-bad')")
        page.locator("#discover-market").scroll_into_view_if_needed()
        page.locator("#discover-market").screenshot(path=SHOT + "/filtro-ubicacion.png")
    page.close()


def test_switching_country_changes_the_label_and_the_lists(panel):
    browser, make_url = panel
    page = browser.new_page(viewport={"width": 1300, "height": 900})
    _open_find(page, make_url())
    page.select_option("#mk-country", "mx")
    assert page.inner_text("#mk-reglabel").strip() == "Estado"
    assert page.locator("#mk-regions input").count() == 32
    page.check("#mk-regions input[value='Jalisco']")
    page.wait_for_function("() => document.querySelector('#mk-summary').textContent.includes('3 lugares')")
    page.select_option("#mk-country", "ar")
    assert page.inner_text("#mk-reglabel").strip() == "Provincia"
    assert page.locator("#mk-regions input:checked").count() == 0     # a new country starts clean
    page.close()


def test_the_applied_places_are_what_find_businesses_estimates(panel, tmp_path, monkeypatch):
    # "Use these places" writes the config: point it at a throwaway copy, never the real one.
    import shutil
    from pathlib import Path
    cfg = tmp_path / "sellbird.yaml"
    shutil.copy(Path(__file__).resolve().parent.parent / "sellbird.yaml", cfg)
    monkeypatch.setattr("sellbird.markets._find_config_file", lambda: str(cfg))
    monkeypatch.setattr("sellbird.config._find_config_file", lambda: str(
        tmp_path / "sellbird.local.yaml" if (tmp_path / "sellbird.local.yaml").exists() else cfg))
    browser, make_url = panel
    page = browser.new_page(viewport={"width": 1300, "height": 900})
    _open_find(page, make_url())
    page.select_option("#mk-country", "co")
    page.check("#mk-regions input[value='Cundinamarca']")
    page.wait_for_function("() => document.querySelector('#mk-summary').textContent.includes('6 lugares')")
    shown = page.evaluate("() => _loc.mk.places")
    page.evaluate("() => document.querySelector('#discover-market .btn-primary').click()")
    page.wait_for_function("() => document.querySelector('#market-info').textContent.includes('Chía')", timeout=10000)
    est = page.evaluate("""async (places) => api('/api/discover/estimate', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({provider: 'apify_maps', cities: places, limit: 30, depth: 30})})""", shown)
    assert est["query_count"] == len(shown) * 4
    page.close()


def test_the_guided_search_step_uses_the_same_picker(panel, tmp_path, monkeypatch):
    import shutil
    from pathlib import Path
    cfg = tmp_path / "sellbird.yaml"
    shutil.copy(Path(__file__).resolve().parent.parent / "sellbird.yaml", cfg)
    monkeypatch.setattr("sellbird.markets._find_config_file", lambda: str(cfg))
    browser, make_url = panel
    page = browser.new_page(viewport={"width": 1100, "height": 1000})
    page.add_init_script("localStorage.setItem('sellbird-lang','es'); localStorage.setItem('sellbird-guide-later','1')")
    page.goto(make_url())
    page.wait_for_function("() => window.hasSpanish && document.querySelector('.section')", timeout=15000)
    page.evaluate("""() => { showTab('today'); const d = document.createElement('div'); d.id = 'jn-host';
        d.innerHTML = journeyPanel({id: 'find', tab: 'discover', action: 'x'}); document.body.prepend(d); journeyFillMarkets(); }""")
    page.wait_for_selector("#jn-country option", state="attached", timeout=10000)
    page.select_option("#jn-country", "pe")
    assert page.inner_text("#jn-reglabel").strip() == "Departamento"
    page.check("#jn-regions input[value='Lima']")
    page.wait_for_function("() => document.querySelector('#jn-summary').textContent.includes('5 lugares')")
    text = page.inner_text("#jn-summary")
    # the test run reads 20 places per search: cost = 5 places x 4 searches x 20 x 0.004
    assert "20 búsquedas" in text and "$1.60" in text
    assert page.locator("#jn-run").inner_text().strip() == "Buscar 20 negocios (prueba)"
    if SHOT:
        page.locator("#jn-host").screenshot(path=SHOT + "/paso-buscar.png")
    page.close()
