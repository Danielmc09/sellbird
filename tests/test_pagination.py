"""Long tables are paged ("1–25 of 43", a page size, Previous / Next), and the small
controls the panel adds (segmented range, funnel columns, language switch) draw sanely."""

import sqlite3

import pytest

from tests.test_spanish_coverage import panel  # noqa: F401  (the fixture)


def _open(panel, hash_):
    browser, make_url = panel
    page = browser.new_page(viewport={"width": 1100, "height": 900})
    page.goto(make_url())
    page.evaluate("document.getElementById('wizard') && document.getElementById('wizard').remove()")
    page.evaluate(f"location.hash='#{hash_}'")
    return page


def _grow(page_db_path):
    c = sqlite3.connect(page_db_path)
    for i in range(10, 53):
        c.execute("INSERT OR IGNORE INTO companies (id,name,domain,website,source,created_at) VALUES (?,?,?,?,?,datetime('now'))",
                  (f"x{i}", f"Empresa Ejemplo {i}", f"x{i}.example.com", f"https://x{i}.example.com", "discover:apify_maps"))
    c.commit()
    c.close()


def test_companies_are_paged(panel):
    from sellbird import dashboard as dash
    _grow(dash.DB_PATH)
    page = _open(panel, "companies")
    page.wait_for_selector("#companies-list .pager")
    assert page.locator("#companies-list tbody tr").count() == 25
    assert "1–25 de" in page.locator(".pager-count").inner_text()
    page.locator(".pager-nav .btn", has_text="Siguiente").click()
    page.wait_for_function("() => document.querySelector('.pager-count').textContent.startsWith('26–')")
    page.select_option(".pager-size select", "50")
    page.wait_for_function("() => document.querySelectorAll('#companies-list tbody tr').length === 49")
    page.close()


def test_language_buttons_do_not_overlap(panel):
    page = _open(panel, "setup")
    page.wait_for_selector("[data-lang-opt]")
    a = page.locator('[data-lang-opt="es"]').bounding_box()
    b = page.locator('[data-lang-opt="en"]').bounding_box()
    assert a["x"] + a["width"] <= b["x"] + 0.5
    page.close()


def test_range_tabs_sit_below_the_funnel_card(panel):
    page = _open(panel, "numbers")
    page.wait_for_selector(".rtabs")
    page.wait_for_selector(".fun-cols")
    card = page.locator("#numbers-funnel .w").bounding_box()
    tabs = page.locator(".rtabs").bounding_box()
    assert tabs["y"] >= card["y"] + card["height"] + 12
    page.close()
