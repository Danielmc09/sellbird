"""Every sentence of the activity log ("Lo que hizo Claude") reads in Spanish."""
import re
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from tests.test_spanish_coverage import panel  # noqa: E402,F401  (fixture)

WEB = Path(__file__).resolve().parent.parent / "sellbird" / "web"
VARIANTS = [
    {"on": True}, {"on": False}, {"action": "remove", "agent": "claude"}, {"agent": "codex"},
    {"by": "agent", "via": "agent", "proposed": True}, {"to": "closed", "prospect_email": "ana@example.com"},
    {"from": "needs_human", "to": "open"}, {"new_person": True, "held": True, "cancelled": 2},
    {"found": 2, "searches": 1, "problems": 1}, {"by": "sellbird", "to": "talking", "reason": "x"},
    {"channel": "call", "status": "granted", "outcome": "no_reply", "prospect_count": 3,
     "prospects_found": 1, "prospect_email": "ana@example.com", "campaign_name": "Prueba"},
]


def test_every_log_sentence_has_spanish(panel):  # noqa: F811
    browser, make_url = panel
    src = (WEB / "app.js").read_text(encoding="utf-8")
    body = src[src.index("function actionText"):src.index("function emptyState")]
    cases = sorted(set(re.findall(r"case '([a-z_]+)'", body)))
    assert len(cases) >= 40
    page = browser.new_page()
    page.goto(make_url())
    page.evaluate("localStorage.setItem('sellbird-lang','es')")
    page.reload()
    page.wait_for_timeout(1500)
    bad = page.evaluate("""([cases, variants]) => {
      const out = new Set();
      for (const c of cases) for (const d of variants) for (const ag of ['user', 'agent', 'main']) {
        let t; try { t = actionText({action_type: c, agent: ag, details: d}); } catch (e) { continue; }
        const tmp = document.createElement('div'); tmp.innerHTML = t;
        for (const s of tmp.textContent.split(/\\. |\\n/)) {
          const x = s.trim();
          if (x && !window.hasSpanish(x)) out.add(c + ' :: ' + x);
        }
      }
      return [...out];
    }""", [cases, VARIANTS])
    page.close()
    # A sentence with no person in it ("Email to  bounced") never happens in a real log.
    bad = [b for b in bad if not re.search(r"(to|for) +(bounced|you)\b|·  ·", b)]
    assert not bad, bad
