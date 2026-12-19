"""Why a person has no email draft yet: each reason gets its own plain answer.
All data is fictional."""

from types import SimpleNamespace

from sellbird.draft_status import draft_status


def person(**kw):
    base = dict(email="ana@example.com", email_status="verified", status="new", score=60)
    base.update(kw)
    return SimpleNamespace(**base)


def ask(p=None, **kw):
    args = dict(engine_on=True, quiet=False, interval_min=15)
    args.update(kw)
    return draft_status(p or person(), **args)


def test_engine_off_offers_to_write_now_and_to_turn_on():
    r = ask(engine_on=False)
    assert r["state"] == "engine_off" and r["actions"] == ["write", "engine"]


def test_engine_on_says_queued_with_the_interval():
    r = ask()
    assert r["state"] == "queued" and "15 minutos" in r["text"] and "write" in r["actions"]


def test_quiet_hours_can_still_be_asked():
    assert ask(quiet=True)["state"] == "quiet"


def test_writing_wins_over_everything():
    assert ask(person(email=""), writing=True)["state"] == "writing"


def test_failure_shows_why_and_allows_retry():
    r = ask(failed="Claude no respondió.")
    assert r["state"] == "failed" and "Claude no respondió." in r["text"] and r["actions"] == ["write"]


def test_unverified_or_missing_email_is_never_written():
    assert ask(person(email_status="guess"))["state"] == "not_deliverable"
    assert ask(person(email_status="invalid"))["state"] == "not_deliverable"
    assert ask(person(email=""))["state"] == "no_email"
    assert "write" not in ask(person(email_status="guess"))["actions"]


def test_already_contacted_and_low_score():
    assert ask(person(status="contacted"))["state"] == "contacted"
    assert ask(person(score=10), min_score=40)["state"] == "below_score"
