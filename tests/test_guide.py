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
    assert len(g["cycle"]) == 7 and g["limits"] and g["faq"] and g["glossary"]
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
