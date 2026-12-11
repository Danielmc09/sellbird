"""The seven-step path: one current step, in order, from numbers Sellbird keeps."""

from sellbird.journey import journey


def _states(stats):
    return {s["id"]: s["state"] for s in journey(stats)}


def test_empty_start_is_step_one():
    steps = journey({})
    assert steps[0]["state"] == "current"
    assert [s["state"] for s in steps].count("current") == 1
    assert all(s["state"] == "todo" for s in steps[1:])


def test_companies_found_but_not_read_is_review():
    st = _states({"companies": 5, "unprofiled": 2})
    assert st["connect"] == st["find"] == "done"
    assert st["review"] == "current"


def test_pending_drafts_make_approve_current():
    st = _states({"companies": 5, "unprofiled": 0, "signals_confirmed": 3, "prospects": 4,
                  "outbox_pending": 2})
    assert st["qualify"] == "done" and st["approve"] == "current"


def test_everything_done_has_no_current_step():
    st = _states({"companies": 5, "unprofiled": 0, "signals_confirmed": 3, "prospects": 4,
                  "outbox_approved": 1, "sent": 3, "conversations": 1})
    assert set(st.values()) == {"done"}


def test_send_step_says_connect_an_inbox_first():
    steps = journey({"companies": 5, "unprofiled": 0, "signals_confirmed": 3, "prospects": 4,
                     "outbox_approved": 2})
    send = next(s for s in steps if s["id"] == "send")
    assert send["state"] == "current" and "Connect an inbox first" in send["text"]
