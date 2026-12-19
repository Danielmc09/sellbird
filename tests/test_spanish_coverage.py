"""No screen may show English that has no Spanish line.

It opens the real dashboard in a browser over a database with fictional data, visits
each screen (and a person, a company and the numbers' detail pages), opens every
folded section, and asks the page's own translator whether each piece of text the
page shows in its English source has a Spanish version. Anything without one must be on the short allowed list below: proper
names, code names such as FOUND_IN_SERP, file names, example data. A new English
sentence anywhere in the panel fails this test until it has a Spanish line.
"""

import asyncio
import json
import re
import socket
import sqlite3
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sellbird import dashboard as dash
from sellbird.signals import seed_signal_catalog
from sellbird.state import StateManager

WEB = Path(__file__).resolve().parent.parent / "sellbird" / "web"

# Text that is allowed to stay as it is.
ALLOWED_PATTERNS = [
    r"^[A-Z0-9_ ./\-]+$",                       # codes and acronyms: FOUND_IN_SERP, SPF, MX
    r"@", r"https?://", r"example\.", r"\.(yaml|env|db|log|md|json)\b", r"^(skills|prompts|data)/",
    r"^\W+$",
    r"^(DataForSEO|Hunter|Serper|TinyFish|YouTube|Reddit|Instantly|Apify|Nimbleway|Twilio|HubSpot|Zapier|Slack|Gmail|Entra|LinkedIn|WhatsApp)\b",
    r"^sellbird ", r"^docker ", r"^Gerente, Inmobiliaria Ejemplo", r"^Inmobiliaria Ejemplo", r"^· Inmobiliaria Ejemplo", r"^Example ", r"^Ana Pérez", r"^To Ana", r"^Pat Example",
    r"Springfield", r"yourcompany\.com", r"^[a-z0-9.\-]+\.(ai|com|io|dev)$", r"apps\.googleusercontent\.com",
    r"command not found",
]
# Fictional data the test itself plants (stored text a person wrote, not panel text).
FIXTURE_TEXT = {
    "Gerente", "Test campaign", "Hola", "Hola Ana", "Bogotá, Colombia", "inmobiliaria", "user",
    "Do you work in Bogotá?", "Someone asked about Example Realty.", "Sounds interesting, tell me more",
    "Hola Ana, I saw your site has no online booking. Pat", "Interested: 1", "Jueves 4 pm",
    "Casa Ejemplo", "Agencia inmobiliaria", "Agencia inmobiliaria · Bogotá", "Bogotá", "inmobiliaria · Bogotá, Colombia",
    "SaaS", "Marketing Agency", "VP Marketing", "Head of Growth", "CMO", "Director of Marketing", "United States",
    "Google Analytics", "Not interested? Just let me know and I won't email you again.",
}


def _allowed(text: str) -> bool:
    return text in FIXTURE_TEXT or any(re.search(p, text) for p in ALLOWED_PATTERNS)


def _seed(db: Path) -> None:
    now = datetime.now(timezone.utc)
    iso = lambda d: (now - timedelta(days=d)).isoformat()   # noqa: E731

    async def go():
        st = StateManager(db_path=str(db))
        await st.init_db()
        await seed_signal_catalog(st)
        for code in ("NO_WEBSITE", "FOUND_IN_SERP", "REVIEW_COUNT", "WHATSAPP_WIDGET"):
            await st.set_signal_status(code, "confirmed")
        wid = await st.add_mention_watch("Inmobiliaria Ejemplo", "brand")
        await st.add_mention(watch_id=wid, term="Inmobiliaria Ejemplo", watch_kind="brand", source="news",
                             url="https://news.example.com/a", title="Example mention",
                             body="Someone asked about Example Realty.", author="pat", posted_at=iso(1))
        await st.add_lead(source="form", via="forms@example.com", email="lead@example.com",
                          name="Pat Example", message="Do you work in Bogotá?")
    asyncio.run(go())
    c = sqlite3.connect(db)
    for i in range(1, 6):
        c.execute("INSERT INTO companies (id,name,domain,website,industry,location,source,source_url,created_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?)", (f"c{i}", f"Inmobiliaria Ejemplo {i}", f"ej{i}.example.com",
                  f"https://ej{i}.example.com", "inmobiliaria", "Bogotá, Colombia", "discover:apify_maps",
                  "https://maps.example.com", iso(i)))
        c.execute("INSERT INTO prospects (id,company_id,first_name,last_name,title,email,email_status,status,phone,created_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?)", (f"p{i}", f"c{i}", "Ana", "Pérez", "Gerente", f"ana@ej{i}.example.com",
                  ["verified", "risky", "guess", "verified", "invalid"][i - 1],
                  ["new", "contacted", "replied", "new", "new"][i - 1], "+573001112233", iso(i)))
    # A company found by search whose site was read but nobody looked for contacts yet.
    c.execute("INSERT INTO companies (id,name,domain,website,industry,location,source,source_url,created_at,profile_checked_at) "
              "VALUES ('c6','Casa Ejemplo','casa.example.com','https://casa.example.com','Agencia inmobiliaria','Bogotá',"
              "'discover:apify_maps','https://maps.example.com',?,?)", (iso(2), iso(1)))
    for n, (code, text, num) in enumerate([("CONTACT_FORM_URL", "https://casa.example.com", None),
                                           ("WHATSAPP_NUMBER", "+573001112244", None),
                                           ("RUNNING_GOOGLE_ADS", "", 0), ("RUNNING_META_ADS", "", 1),
                                           ("NO_SCHEMA_MARKUP", "", 0), ("NO_ONLINE_BOOKING", "", 1),
                                           ("YC_BACKED", "", 0), ("ACCELERATOR", "", 0), ("FUNDING_ROUND", "", 0),
                                           ("BLOCKS_AI_CRAWLERS", "", 0), ("TECH_STACK", "Google Analytics", None)]):
        c.execute("INSERT OR IGNORE INTO observations (id,company_id,signal_code,collector,value_num,value_text,observed_at) "
                  "VALUES (?,?,?,?,?,?,?)", (f"ob{n}", "c6", code, "test", num, text, iso(1)))
    c.execute("INSERT INTO campaigns (id,name,channel,sequence_json,prospect_ids_json,status,created_at) "
              "VALUES ('k1','Test campaign','email',?,?,'active',?)",
              (json.dumps([{"step": 1, "subject": "Hola", "body": "Hola Ana"}]), json.dumps(["p1", "p2"]), iso(2)))
    for n, (status, kind) in enumerate([("pending_review", "sequence"), ("approved", "sequence"),
                                        ("sent", "sequence"), ("pending_review", "reply")]):
        c.execute("INSERT INTO outbox (id,campaign_id,prospect_id,step,kind,to_email,subject,body,status,send_at,created_at,updated_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (f"o{n}", "k1", f"p{n + 1}", 1, kind, f"ana@ej{n + 1}.example.com",
                  "Quick question", "Hola Ana,\n\nI saw your site has no online booking.\n\nPat", status, iso(0), iso(1), iso(1)))
    c.execute("INSERT INTO conversations (id,prospect_id,campaign_id,channel,thread_json,intent,stage,status,created_at,updated_at) "
              "VALUES ('v1','p3','k1','email',?,'interested','engaged','open',?,?)",
              (json.dumps([{"role": "prospect", "content": "Sounds interesting, tell me more", "timestamp": iso(1)}]), iso(1), iso(1)))
    c.execute("INSERT INTO suppressions (id,kind,value,reason,source,created_at) VALUES ('s1','email','nope@example.com','replied STOP','reply',?)", (iso(3),))
    c.execute("INSERT INTO meetings (id,prospect_id,starts_at,note,recorded_by,status,created_at) VALUES ('m1','p3',?,'intro','you','booked',?)", (iso(-2), iso(0)))
    c.execute("INSERT INTO runs (id,stage,status,provider,records,cost_usd,started_at,ended_at) VALUES ('r1','discover','done','apify_maps',20,0.48,?,?)", (iso(1), iso(1)))
    for n, kind in enumerate(("email_written", "contact_logged", "contact_added", "whatsapp_manual", "meeting_booked", "stage_change")):
        c.execute("INSERT INTO actions (id,action_type,agent,details_json,created_at) VALUES (?,?,?,?,?)",
                  (f"a{n}", kind, "writer", json.dumps({"to": "meeting_booked", "channel": "call", "outcome": "accepted", "new_person": True}), iso(1)))
    c.execute("INSERT INTO whatsapp_messages (id,prospect_id,phone,direction,kind,body,status,drafted_by,created_at) VALUES ('w1','p1','+573001112233','out','text','Hola','pending_review','agent',?)", (iso(0),))
    c.execute("INSERT INTO social_posts (id,playbook,platform,body,status,drafted_by,created_at) VALUES ('sp1','customer-questions','linkedin','Example post','pending_review','agent',?)", (iso(0),))
    c.commit()
    c.close()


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
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(dash.app, host="127.0.0.1", port=port, log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        with sync.sync_playwright() as p:
            try:
                try:
                    browser = p.chromium.launch()
                except Exception:   # a Chromium installed outside Playwright's own folder
                    import os
                    path = os.environ.get("CHROMIUM_PATH", "/opt/pw-browsers/chromium")
                    browser = p.chromium.launch(executable_path=path, args=["--no-sandbox"])
            except Exception:
                server.should_exit = True
                mp.undo()
                pytest.skip("Playwright has no Chromium here")
            # The token store is re-pointed for every test, so the unlock link is made when used.
            yield browser, (lambda: dash.dashboard_url("127.0.0.1", port))
            browser.close()
        server.should_exit = True
        thread.join(timeout=5)
    mp.undo()


COLLECT = """() => {
  const out = new Set();
  const skip = new Set(['SCRIPT', 'STYLE', 'CODE', 'PRE', 'TEXTAREA']);
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())) {
    const el = n.parentElement;
    if (!el || skip.has(el.tagName) || (el.closest('#guide-body')) || el.closest('[translate=no]')) continue;
    const t = n.nodeValue.replace(/\\s+/g, ' ').trim();
    if (t) out.add(t);
  }
  document.querySelectorAll('[placeholder],[title],[aria-label]').forEach(e =>
    ['placeholder', 'title', 'aria-label'].forEach(a => { const v = e.getAttribute(a); if (v) out.add(v.replace(/\\s+/g, ' ').trim()); }));
  document.querySelectorAll('option').forEach(o => out.add(o.textContent.trim()));
  return [...out].filter(t => /[A-Za-z]{3,}/.test(t) && window.hasSpanish(t) === false);
}"""


def test_no_screen_shows_untranslated_english(panel):
    browser, make_url = panel
    url = make_url()
    page = browser.new_page(viewport={"width": 1300, "height": 900})
    page.add_init_script("localStorage.setItem('sellbird-lang','en'); localStorage.setItem('sellbird-guide-later','1')")
    page.goto(url)
    page.wait_for_function("window.hasSpanish && document.querySelector('.section')", timeout=15000)
    ids = page.evaluate("[...document.querySelectorAll('.section')].map(s => s.id)")
    steps = [f"showTab('{i}')" for i in ids if i != "guide"] + [
        "openPerson('p3')", "openPerson('p1')", "showTab('companies')",
        "showCompanyContacts(_companies.findIndex(c => c.id === 'c6'))",
        "showTab('companies')", "showCompanyContacts(_companies.findIndex(c => c.id === 'c1'))",
        "openStat('people')", "openStat('sent')", "openStat('conversations')", "openStat('queue')"]
    found: dict[str, list[str]] = {}
    for code in steps:
        page.evaluate("c => { try { eval(c); } catch (e) {} }", code)
        page.wait_for_timeout(700)
        page.evaluate("() => { document.querySelectorAll('.draft-head').forEach(b => { try { b.click(); } catch (e) {} });"
                      " document.querySelectorAll('details').forEach(d => { d.open = true; }); }")
        page.wait_for_timeout(250)
        for text in page.evaluate(COLLECT):
            if not _allowed(text):
                found.setdefault(text, []).append(code)
    page.close()
    assert not found, "English text without a Spanish line:\n" + "\n".join(
        f"  {t!r}  (on {', '.join(sorted(set(w)))[:80]})" for t, w in sorted(found.items()))


# Lines a person reported seeing in English, with the numbers they had. Each needs a Spanish line
# whatever the data on screen happens to be.
REPORTED = [
    "Turn off", "seen on 40 companies so far", "seen on 1 company so far", "included in the search above",
    "included in the business listing lookup", "free (homepage HTML)", "free (sitemap.xml)",
    "~$0.002 per Maps search of up to 100 results (paid SERP API)",
    "~$0.006 per search at depth 30 (paid SERP API, Live endpoint)", "only recorded above 75% confidence",
    "free (public job-board feed, one request)", "free (careers page or public job-board feed)",
    "Discovery: who exists", "Profile: what they are", "People: who decides", "Contactability: can you reach them",
    "No website at all", "Running Google Ads", "WhatsApp chat button on the site", "Missing structured data",
    "Nothing to review", "All approved", "Approval mode", "Get started", "Warm up your mailbox", "Open Your company",
    "What Claude can't do", "Save SMTP", "Test connection", "Show", "Your agent", "0 meetings", "Found via apify_maps",
    # SPEC 17: where to look, and sites that did not answer
    "1 website did not answer", "3 websites did not answer", "(no connection or the site is down).",
    "Sellbird tries them again in a few days, or press Enrich to try now.", "Another city (optional)",
    "8 places · 32 searches · about $3.84 with Apify", "1 place · 4 searches · about $0.48 with Apify",
    "Could not count the places.", "Use these places", "Searching now:",
]


def test_every_line_a_person_reported_has_a_spanish_line(panel):
    browser, make_url = panel
    url = make_url()
    page = browser.new_page()
    page.add_init_script("localStorage.setItem('sellbird-lang','en')")
    page.goto(url)
    page.wait_for_function("() => !!window.hasSpanish", timeout=15000)
    missing = [t for t in REPORTED if not page.evaluate("t => window.hasSpanish(t)", t)]
    page.close()
    assert not missing, "No Spanish line for: " + "; ".join(missing)
    # the check itself notices a sentence nobody translated
    page = browser.new_page()
    page.goto(url)
    page.wait_for_function("() => !!window.hasSpanish", timeout=15000)
    assert page.evaluate("() => window.hasSpanish('Nobody has ever translated this sentence about pelicans.')") is False
    page.close()


# What the server sends (catalogs, provider blurbs, status messages) is checked too, since a screen
# that is not open in the crawl above can still show it.
ENDPOINTS = ("/api/setup-status /api/suite /api/recommended /api/settings /api/tools /api/offer /api/markets "
             "/api/mail-presets /api/sellbird/status /api/texting /api/whatsapp /api/hubspot /api/leads /api/mentions "
             "/api/social /api/events /api/email-records /api/agent /api/limits /api/interviews /api/pipeline "
             "/api/sending-mode /api/discover/providers /api/journey /api/today /api/signals").split()
SPANISH_ALREADY = re.compile(r"[áéíóúñ¿¡]|\b(de|el|la|que|para|con|los|las|una|por)\b|LFPDPPP|RGPD")
SERVER_DATA = re.compile(r"Example|Ejemplo|Pérez|Hola|Jueves|Test campaign|Pat\b|, [A-Z]{2}$|, [A-Z][a-zé]+$|^[A-Z][a-zé]+ [A-Z][a-zé]+, ")
SERVER_SPOKEN = """async (eps) => {
  const out = {};
  const walk = (v, acc) => { if (typeof v === 'string') acc.add(v); else if (Array.isArray(v)) v.forEach(x => walk(x, acc));
    else if (v && typeof v === 'object') Object.entries(v).forEach(([k, x]) => { if (!['regions', 'cities', 'places'].includes(k)) walk(x, acc); }); };  // place names are data
  for (const e of eps) {
    const acc = new Set();
    try { walk(await api(e), acc); } catch (x) { continue; }
    out[e] = [...acc].filter(t => /[A-Za-z]{3,}/.test(t) && /\s/.test(t.trim()) && t.length < 900 && window.hasSpanish(t) === false);
  }
  return out;
}"""


def test_what_the_server_sends_has_spanish_lines_too(panel):
    browser, make_url = panel
    url = make_url()
    page = browser.new_page()
    page.add_init_script("localStorage.setItem('sellbird-lang','en')")
    page.goto(url)
    page.wait_for_function("() => !!window.hasSpanish", timeout=15000)
    sent = page.evaluate(SERVER_SPOKEN, ENDPOINTS)
    page.close()
    found = {}
    for endpoint, texts in sent.items():
        for t in texts:
            if not (_allowed(t) or SPANISH_ALREADY.search(t) or SERVER_DATA.search(t)):
                found.setdefault(t, []).append(endpoint)
    assert not found, "Server text without a Spanish line:\n" + "\n".join(
        f"  {t[:160]!r}  ({', '.join(w)})" for t, w in sorted(found.items()))


def test_calendar_dates_and_hours_are_spanish(panel):
    """The week title used to read '7 de dic to 13, 2026' and the hours followed the browser, not the panel."""
    browser, make_url = panel
    page = browser.new_page(viewport={"width": 1300, "height": 900}, locale="en-US")
    page.add_init_script("localStorage.setItem('sellbird-lang','es'); localStorage.setItem('sellbird-guide-later','1')")
    page.goto(make_url())
    page.wait_for_function("window.hasSpanish && document.querySelector('.section')", timeout=15000)
    page.evaluate("showTab('calendar')")
    page.wait_for_selector(".cal-title", timeout=10000)
    title = page.inner_text(".cal-title")
    assert " to " not in title and " al " in title, title
    hours = page.evaluate("[...document.querySelectorAll('#calendar-body *')].map(e => e.children.length ? '' : e.textContent).join(' ')")
    assert " AM" not in hours and " PM" not in hours, hours[:200]
    page.close()
