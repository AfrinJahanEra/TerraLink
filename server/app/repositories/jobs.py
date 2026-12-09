from dataclasses import dataclass
from datetime import datetime

# A job whose worker has been silent this long is assumed dead and goes back in the queue.
STALE_AFTER_MINUTES = 10


@dataclass(frozen=True)
class Job:
    id: int
    type: str
    payload: dict
    attempts: int
    max_attempts: int


class JobsRepository:
    """The job queue in the `jobs` table. FOR UPDATE SKIP LOCKED means two workers never get the same job."""

    def __init__(self, db):
        self.db = db

    async def enqueue(self, job_type: str, payload: dict | None = None, *, run_after: datetime | None = None) -> int:
        return await self.db.fetchval(
            "insert into jobs (type, payload, run_after) values ($1, $2, coalesce($3, now())) returning id",
            job_type,
            payload or {},
            run_after,
        )

    async def claim(self) -> Job | None:
        """Takes the oldest job that is due, marks it running, and counts the attempt. None when nothing is due."""
        row = await self.db.fetchrow(
            """update jobs set status = 'running', locked_at = now(), attempts = attempts + 1
               where id = (select id from jobs where status = 'queued' and run_after <= now()
                           order by run_after, id limit 1 for update skip locked)
               returning id, type, payload, attempts, max_attempts"""
        )
        return Job(**row) if row else None

    async def succeed(self, job_id: int, result: dict | None) -> None:
        await self.db.execute(
            """update jobs set status = 'succeeded', locked_at = null, result = $2, error = null,
                      finished_at = now() where id = $1""",
            job_id,
            result,
        )

    async def retry_later(self, job_id: int, error: str, delay_seconds: float) -> None:
        await self.db.execute(
            """update jobs set status = 'queued', locked_at = null, error = $2,
                      run_after = now() + make_interval(secs => $3) where id = $1""",
            job_id,
            error,
            delay_seconds,
        )

    async def fail(self, job_id: int, error: str) -> None:
        await self.db.execute(
            "update jobs set status = 'failed', locked_at = null, error = $2, finished_at = now() where id = $1",
            job_id,
            error,
        )

    async def requeue_stale(self) -> int:
        """Puts jobs back in the queue whose worker died while running them. Returns how many."""
        rows = await self.db.fetch(
            """update jobs set status = 'queued', locked_at = null,
                      error = 'The worker stopped before finishing this job.'
               where status = 'running' and locked_at < now() - make_interval(mins => $1) returning id""",
            STALE_AFTER_MINUTES,
        )
        return len(rows)
