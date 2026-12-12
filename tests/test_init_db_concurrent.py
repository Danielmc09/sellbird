"""A first page load calls init_db many times at once on a new database."""

import asyncio

from sellbird.state import StateManager


def test_concurrent_init_db_on_a_new_file(tmp_path):
    async def go():
        db = str(tmp_path / "fresh.db")
        await asyncio.gather(*(StateManager(db_path=db).init_db() for _ in range(12)))
        # And again on the migrated file: nothing to do, nothing breaks.
        await StateManager(db_path=db).init_db()

    asyncio.run(go())
