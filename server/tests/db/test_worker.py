import asyncio
from datetime import UTC, datetime, timedelta

import pytest_asyncio

from app.core.config import Settings
from app.db.pool import create_pool
from app.repositories.jobs import JobsRepository
from app.worker import backoff_seconds, run_forever, run_one
from tests.db.conftest import URL

KIND = "worker-test"


@pytest_asyncio.fixture
async def pool():
    pool = await create_pool(Settings(_env_file=None, database_url=URL), max_size=4)
    await pool.execute("delete from jobs")
    yield pool
    await pool.execute("delete from jobs")
    await pool.close()


async def row(pool, job_id):
    return await pool.fetchrow("select * from jobs where id = $1", job_id)


async def test_a_job_runs_and_its_result_is_stored(pool):
    job_id = await JobsRepository(pool).enqueue("ping", {"n": 1})
    assert await run_one(pool) is True
    done = await row(pool, job_id)
    assert done["status"] == "succeeded" and done["result"] == {"pong": {"n": 1}} and done["attempts"] == 1
    assert done["finished_at"] is not None and done["locked_at"] is None


async def test_an_empty_queue_is_reported(pool):
    assert await run_one(pool) is False


async def test_jobs_run_oldest_first(pool):
    jobs, order = JobsRepository(pool), []

    async def record(job):
        order.append(job.payload["n"])

    handlers = {KIND: record}
    for n in (1, 2, 3):
        await jobs.enqueue(KIND, {"n": n})
    while await run_one(pool, handlers):
        pass
    assert order == [1, 2, 3]


async def test_a_job_that_is_not_due_yet_waits(pool):
    jobs = JobsRepository(pool)
    later = await jobs.enqueue("ping", run_after=datetime.now(UTC) + timedelta(hours=1))
    assert await run_one(pool) is False
    assert (await row(pool, later))["status"] == "queued"


async def test_a_failing_job_is_retried_later_then_fails_for_good(pool):
    async def broken(job):
        raise RuntimeError("the satellite service is down")

    job_id = await JobsRepository(pool).enqueue(KIND)
    await pool.execute("update jobs set max_attempts = 2 where id = $1", job_id)

    await run_one(pool, {KIND: broken})
    first = await row(pool, job_id)
    assert first["status"] == "queued" and first["attempts"] == 1
    assert "satellite service is down" in first["error"]
    assert first["run_after"] > datetime.now(UTC) + timedelta(seconds=5)  # backed off, not retried straight away

    await pool.execute("update jobs set run_after = now() where id = $1", job_id)
    await run_one(pool, {KIND: broken})
    last = await row(pool, job_id)
    assert last["status"] == "failed" and last["attempts"] == 2 and last["finished_at"] is not None
    assert await run_one(pool, {KIND: broken}) is False


async def test_a_job_nobody_handles_fails_at_once(pool):
    job_id = await JobsRepository(pool).enqueue("mystery")
    await run_one(pool, {})
    failed = await row(pool, job_id)
    assert failed["status"] == "failed" and "No handler" in failed["error"] and failed["attempts"] == 1


async def test_two_workers_at_once_never_run_the_same_job(pool):
    jobs, seen = JobsRepository(pool), []

    async def slow(job):
        seen.append(job.id)
        await asyncio.sleep(0.05)

    for n in range(6):
        await jobs.enqueue(KIND, {"n": n})

    async def worker():
        while await run_one(pool, {KIND: slow}):
            pass

    await asyncio.gather(worker(), worker(), worker())
    assert sorted(seen) == sorted(set(seen)) and len(seen) == 6
    assert await pool.fetchval("select count(*) from jobs where status = 'succeeded'") == 6


async def test_a_job_whose_worker_died_goes_back_in_the_queue(pool):
    jobs = JobsRepository(pool)
    job_id = await jobs.enqueue("ping")
    await jobs.claim()  # a worker takes it, then vanishes
    assert await jobs.requeue_stale() == 0  # not stale yet
    await pool.execute("update jobs set locked_at = now() - interval '30 minutes' where id = $1", job_id)
    assert await jobs.requeue_stale() == 1
    assert (await row(pool, job_id))["status"] == "queued"
    assert await run_one(pool) is True and (await row(pool, job_id))["status"] == "succeeded"


async def test_a_stale_job_that_has_used_all_its_attempts_is_failed_not_queued_for_ever(pool):
    # A job that kills the worker every time (for example by running it out of memory) must not loop for ever.
    jobs = JobsRepository(pool)
    job_id = await jobs.enqueue("ping")
    await pool.execute("update jobs set max_attempts = 1 where id = $1", job_id)
    await jobs.claim()  # attempt 1 of 1, then the worker dies
    await pool.execute("update jobs set locked_at = now() - interval '30 minutes' where id = $1", job_id)
    assert await jobs.requeue_stale() == 0
    stuck = await row(pool, job_id)
    assert (
        stuck["status"] == "failed" and "used all its attempts" in stuck["error"] and stuck["finished_at"] is not None
    )
    assert await run_one(pool) is False


async def test_a_slow_worker_cannot_overwrite_the_job_another_worker_took_over(pool):
    jobs = JobsRepository(pool)
    job_id = await jobs.enqueue("ping")
    slow = await jobs.claim()  # worker A takes it and stalls
    await pool.execute("update jobs set locked_at = now() - interval '30 minutes' where id = $1", job_id)
    assert await jobs.requeue_stale() == 1
    fast = await jobs.claim()  # worker B takes it over
    assert fast.id == slow.id and fast.locked_at != slow.locked_at

    await jobs.succeed(slow.id, {"from": "A"}, slow.locked_at)  # A wakes up and reports, but no longer holds the job
    assert (await row(pool, job_id))["status"] == "running"
    await jobs.fail(slow.id, "A's late failure", slow.locked_at)
    assert (await row(pool, job_id))["status"] == "running"

    await jobs.succeed(fast.id, {"from": "B"}, fast.locked_at)
    done = await row(pool, job_id)
    assert done["status"] == "succeeded" and done["result"] == {"from": "B"}
    # Once it is finished nothing, not even a call with no claim, can change it again.
    await jobs.retry_later(job_id, "late", 5)
    assert (await row(pool, job_id))["status"] == "succeeded"


async def test_emails_go_before_older_jobs_and_each_lane_takes_only_its_own_jobs(pool):
    jobs = JobsRepository(pool)
    scan = await jobs.enqueue("satellite_observe")  # heavy, and the oldest
    ping = await jobs.enqueue("ping")  # light
    mail = await jobs.enqueue("send_email", {"kind": "task_reminder"})  # light and urgent, the newest

    assert (await jobs.claim("heavy")).id == scan  # the heavy lane never takes an email or a ping
    assert (await jobs.claim("heavy")) is None
    assert (await jobs.claim("light")).id == mail  # urgent first, although it was queued last
    assert (await jobs.claim("light")).id == ping
    assert await jobs.claim("light") is None

    again = await jobs.enqueue("satellite_waste_scan")
    mail_two = await jobs.enqueue("send_whatsapp", {"report_id": "R-1"})
    assert (await jobs.claim("all")).id == mail_two  # one worker doing everything also puts people first
    assert (await jobs.claim("all")).id == again


async def test_the_loop_drains_the_queue_and_stops_when_told(pool):
    jobs, stop = JobsRepository(pool), asyncio.Event()
    for n in range(3):
        await jobs.enqueue("ping", {"n": n})
    task = asyncio.create_task(run_forever(pool, stop))
    for _ in range(50):
        if await pool.fetchval("select count(*) from jobs where status = 'succeeded'") == 3:
            break
        await asyncio.sleep(0.1)
    stop.set()
    await asyncio.wait_for(task, timeout=5)
    assert await pool.fetchval("select count(*) from jobs where status = 'succeeded'") == 3


def test_the_retry_delay_grows():
    assert [backoff_seconds(n) for n in (1, 2, 3)] == [10, 40, 90]
