"""The in-panel guide: every topic is complete and every button goes to a real screen."""
import json
import re
import subprocess
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "sellbird" / "web"


def _guide() -> dict:
    code = "global.window={};require(%s);console.log(JSON.stringify(window.GUIDE))" % json.dumps(str(WEB / "guide.js"))
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


def _screens() -> set:
    src = (WEB / "app.js").read_text(encoding="utf-8")
    block = src.split("const SCREENS = {", 1)[1].split("};", 1)[0]
    return set(re.findall(r"^\s*(\w+):\s*\{place:", block, re.M))


def test_every_topic_explains_what_how_example_and_expectation():
    g = _guide()
    assert len(g["cycle"]) == 9 and g["limits"] and g["faq"] and g["glossary"]
    items = [i for t in g["topics"] for i in t["items"]]
    assert len(items) >= 20
    for it in items:
        for key in ("h", "what", "example", "expect"):
            assert it[key].strip(), (it["h"], key)
        assert len(it["steps"]) >= 2, it["h"]


def test_every_guide_button_opens_a_real_screen():
    screens = _screens()
    for t in _guide()["topics"]:
        for it in t["items"]:
            assert it["go"][0] in screens, it["h"]


def test_the_guide_is_wired_into_the_panel():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert '<div id="guide" class="section' in html and "/static/guide.js" in html
    assert "guide" in _screens()


def test_the_screen_by_screen_guide_covers_every_screen_with_a_page():
    g = _guide()
    covered = [s["s"] for s in g["screens"]]
    assert len(covered) == len(set(covered))
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for s in g["screens"]:
        assert s["s"] in _screens(), s["s"]
        assert s["t"].strip() and s["what"].strip(), s["s"]
        for label, text in s["b"]:
            assert label.strip() and text.strip(), (s["s"], label)
    # every top-level screen that holds buttons is explained
    for must in ("today", "outbox", "discover", "signals", "settings", "company", "prospects"):
        assert must in covered
    assert 'id="guide-body"' in html


def test_every_screen_has_its_own_help_inside_the_screen():
    """«Ayuda de esta pantalla» opens help written for that screen, in that screen."""
    g = _guide()
    by_id = {s["s"]: s for s in g["screens"]}
    for screen in _screens() - {"guide"}:
        sc = by_id.get(screen)
        assert sc, f"{screen} has no help of its own"
        assert len(sc["steps"]) >= 2 and sc["go"] and sc["place"], screen
        for target, label in sc["go"]:
            assert target in _screens() and label.strip(), (screen, target)
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "toggleScreenHelp(" in js and 'id="screen-help-btn"' in js
    # the button no longer jumps to the global guide
    assert "onclick=\"openGuideFor(' + jsq(id) + ')\">Help for this screen" not in js


def test_the_guide_and_the_path_in_today_are_the_same_nine_steps():
    """One list, not two: same order and same name as «Tu camino» in Hoy."""
    from sellbird.journey import STEPS

    script = ("global.window={I18N_ES_PATTERNS:[]};for (const f of process.argv.slice(1)) require(f);"
              "console.log(JSON.stringify(window.I18N_ES))")
    es = json.loads(subprocess.run(
        ["node", "-e", script] + [str(WEB / n) for n in ("i18n-es.js", "i18n-es-2.js", "i18n-es-3.js", "i18n-es-4.js")],
        capture_output=True, text=True, check=True).stdout)
    path = [es[label] for _id, label, *_ in STEPS]
    assert [name for name, _text in _guide()["cycle"]] == path
