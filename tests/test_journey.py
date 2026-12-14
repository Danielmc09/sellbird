"""The nine-step path: one current step, in order, from numbers Sellbird keeps."""

from sellbird.journey import journey


def _states(stats):
    return {s["id"]: s["state"] for s in journey(stats)}


def test_empty_start_is_step_one():
    steps = journey({})
    assert steps[0]["state"] == "current"
    assert [s["state"] for s in steps].count("current") == 1
    assert all(s["state"] == "todo" for s in steps[1:])


def test_companies_found_but_not_read_is_review():
    st = _states({"companies": 5, "unprofiled": 2, "company_named": True, "ideal_set": True})
    assert st["connect"] == st["find"] == st["ideal"] == "done"
    assert st["review"] == "current"


def test_pending_drafts_make_approve_current():
    st = _states({"companies": 5, "unprofiled": 0, "company_named": True, "ideal_set": True, "prospects": 4,
                  "outbox_pending": 2})
    assert st["qualify"] == "done" and st["approve"] == "current"


def test_everything_done_has_no_current_step():
    st = _states({"companies": 5, "unprofiled": 0, "company_named": True, "ideal_set": True, "prospects": 4,
                  "outbox_approved": 1, "sent": 3, "conversations": 1})
    assert set(st.values()) == {"done"}


def test_send_step_says_connect_an_inbox_first():
    steps = journey({"companies": 5, "unprofiled": 0, "company_named": True, "ideal_set": True, "prospects": 4,
                     "outbox_approved": 2})
    send = next(s for s in steps if s["id"] == "send")
    assert send["state"] == "current" and "Connect an inbox first" in send["text"]


def test_every_step_explains_itself_in_plain_words():
    steps = journey({})
    assert all(s["help"] and len(s["help"]) > 30 for s in steps)


def test_every_journey_text_has_a_spanish_line():
    """The path is the first thing Angel sees: no step may stay in English."""
    import json
    import subprocess
    from pathlib import Path

    from sellbird.journey import AFTER, HELP, WHY

    root = Path(__file__).resolve().parent.parent
    script = ("global.window={I18N_ES_PATTERNS:[]};require(process.argv[1]);require(process.argv[2]);"
              "console.log(JSON.stringify(Object.keys(window.I18N_ES)))")
    keys = set(json.loads(subprocess.run(
        ["node", "-e", script, str(root / "sellbird" / "web" / "i18n-es.js"),
         str(root / "sellbird" / "web" / "i18n-es-2.js")],
        capture_output=True, text=True, check=True).stdout))
    texts = {s["label"] for s in journey({})} | {s["text"] for s in journey({})} | \
            {s["action"] for s in journey({})} | set(HELP.values()) | set(WHY.values()) | set(AFTER.values())
    assert not (texts - keys), sorted(texts - keys)


def test_ideal_customer_comes_before_the_search():
    steps = journey({"company_named": True, "tools_connected": True})
    assert [s["id"] for s in steps][:4] == ["name", "connect", "ideal", "find"]
    assert steps[2]["state"] == "current"


def test_unnamed_company_is_the_first_step_and_blocks_nothing_else_from_showing():
    steps = journey({"companies": 5, "ideal_set": True})
    assert steps[0]["id"] == "name" and steps[0]["state"] == "current"
    assert _states({"company_named": True})["name"] == "done"


def test_a_later_step_is_never_done_before_the_current_one():
    """Sorting by fit must not show as done while "Complete the data" is still open."""
    steps = journey({"company_named": True, "ideal_set": True, "tools_connected": True, "companies": 40,
                     "unprofiled": 3, "prospects": 5})
    states = {s["id"]: s["state"] for s in steps}
    assert states["review"] == "current" and states["qualify"] == "todo"


def test_every_step_has_one_action_and_a_finish_condition():
    for s in journey({}):
        assert s["todo"] and s["done_when"].startswith("Termina")


def test_review_is_done_only_when_nothing_is_left_to_read_or_search():
    base = {"company_named": True, "ideal_set": True, "tools_connected": True, "companies": 5}
    assert _states({**base, "people_pending": 2})["review"] == "current"
    assert _states({**base})["review"] == "done"


def test_review_shows_a_mini_checklist_with_progress():
    steps = journey({"company_named": True, "ideal_set": True, "companies": 10, "unprofiled": 4,
                     "enrich": {"total": 10, "missing": {"Website read": 4, "Person named": 10}}})
    review = next(s for s in steps if s["id"] == "review")
    got = {c["label"]: (c["done"], c["total"]) for c in review["checklist"]}
    assert got["Sitios leídos"] == (6, 10) and got["Dueño encontrado"] == (0, 10)


def test_a_skipped_step_counts_as_done_but_only_if_it_may_be_skipped():
    base = {"company_named": True, "ideal_set": True, "tools_connected": True, "companies": 5, "unprofiled": 2}
    assert _states({**base, "skipped": ["review"]})["review"] == "done"
    assert _states({**base, "skipped": ["name"]})["review"] == "current"


def test_review_is_not_done_when_no_site_was_really_read():
    base = {"company_named": True, "ideal_set": True, "tools_connected": True, "companies": 5,
            "unprofiled": 0, "people_pending": 0, "prospects": 3}
    assert _states({**base, "sites_read": 0})["review"] == "current"
    assert _states({**base, "sites_read": 0})["qualify"] == "todo"
    assert _states({**base, "sites_read": 2})["review"] == "done"
    text = next(s["text"] for s in journey({**base, "sites_read": 0}) if s["id"] == "review")
    assert "No se pudo leer ningún sitio" in text
    # The person may still skip it on purpose.
    assert _states({**base, "sites_read": 0, "skipped": ["review"]})["review"] == "done"


def test_step_one_also_needs_to_know_what_is_sold():
    base = {"company_named": True}
    assert _states({**base, "product_set": False})["name"] == "current"
    assert _states({**base, "product_set": True})["name"] == "done"
    assert _states(base)["name"] == "done"   # an absent count means "not asked"
