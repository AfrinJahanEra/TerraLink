"""Job lanes: what the claim passes to the database, and the lane rules, without a database."""

import pytest

from app.repositories.jobs import HEAVY_TYPES, LANES, URGENT_TYPES, JobsRepository


class FakeDb:
    def __init__(self):
        self.calls = []

    async def fetchrow(self, sql, *args):
        self.calls.append((sql, args))
        return None


async def test_the_lane_and_the_two_type_lists_are_what_the_query_is_given():
    db = FakeDb()
    for lane in LANES:
        assert await JobsRepository(db).claim(lane) is None
    assert [call[1] for call in db.calls] == [(list(HEAVY_TYPES), list(URGENT_TYPES), lane) for lane in LANES]
    # Every parameter appears in the SQL, so Postgres can type each of them in every lane.
    sql = db.calls[0][0]
    assert all(placeholder in sql for placeholder in ("$1", "$2", "$3"))
    assert sql.index("(type = any($2::text[])) desc") < sql.index("run_after, id")  # urgent first, then the oldest


async def test_the_default_is_one_worker_doing_everything_and_an_unknown_lane_is_refused():
    db = FakeDb()
    await JobsRepository(db).claim()
    assert db.calls[0][1][2] == "all"
    with pytest.raises(ValueError):
        await JobsRepository(db).claim("fast")


def test_the_urgent_and_heavy_lists_do_not_overlap_and_name_real_job_types():
    from types import SimpleNamespace

    from app.core.config import Settings
    from app.worker import pool_handlers

    assert not set(URGENT_TYPES) & set(HEAVY_TYPES)
    handlers = pool_handlers(
        object(), object(), Settings(_env_file=None), mailer=SimpleNamespace(), whatsapp_sender=SimpleNamespace()
    )
    assert set(HEAVY_TYPES) | set(URGENT_TYPES) <= set(handlers)
