"""A site that never answered is not '0 facts': it is counted apart and tried again soon."""

import asyncio
import sqlite3

from sellbird.state import StateManager


def _db(tmp_path):
    from sellbird.signals import seed_signal_catalog
    st = StateManager(str(tmp_path / "t.db"))
    asyncio.run(st.init_db())
    asyncio.run(seed_signal_catalog(st))
    return st, sqlite3.connect(str(tmp_path / "t.db"))


def test_an_unread_site_is_retried_after_three_days_not_ninety(tmp_path):
    st, db = _db(tmp_path)
    db.execute("INSERT INTO companies (id,name,domain,source,profile_checked_at) VALUES "
               "('down','EmpresaA','empresaa.example.com','x', datetime('now','-4 days'))")
    db.execute("INSERT INTO companies (id,name,domain,source,profile_checked_at) VALUES "
               "('fresh','EmpresaB','empresab.example.com','x', datetime('now','-1 days'))")
    db.execute("INSERT INTO companies (id,name,domain,source,profile_checked_at) VALUES "
               "('read','EmpresaC','empresac.example.com','x', datetime('now','-10 days'))")
    db.execute("INSERT INTO observations (id, company_id, signal_code, collector, run_id, observed_at) "
               "VALUES ('o1','read','SITE_EMAIL','profile','r1', datetime('now','-10 days'))")
    db.commit()
    due = {c["id"] for c in asyncio.run(st.companies_needing_profile())}
    assert due == {"down"}        # tried 4 days ago, never read; the one tried yesterday waits; the read one waits 90
    assert asyncio.run(st.count_companies_needing_profile()) == 1


def test_people_search_counts_agree_with_the_search_itself(tmp_path):
    """The panel's 'to search' number and the companies the search takes are one query."""
    st, db = _db(tmp_path)
    for i in range(3):
        db.execute("INSERT INTO companies (id,name,domain,source,prospects_checked_at) VALUES (?,?,?,?, datetime('now','-5 days'))",
                   (f"c{i}", f"Empresa{i}", f"e{i}.example.com", "x"))
    db.execute("INSERT INTO companies (id,name,domain,source) VALUES ('nosite','EmpresaZ','','x')")
    db.commit()
    assert asyncio.run(st.count_companies_needing_prospects()) == 0            # looked at 5 days ago (14-day window)
    db.execute("UPDATE companies SET prospects_checked_at = datetime('now','-20 days') WHERE id='c0'")
    db.commit()
    n = asyncio.run(st.count_companies_needing_prospects())
    assert n == len(asyncio.run(st.companies_needing_prospects(limit=500))) == 1
    assert asyncio.run(st.count_companies_needing_prospects(include_no_domain=True)) == 2
