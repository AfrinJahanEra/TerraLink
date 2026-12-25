from dataclasses import dataclass
from datetime import datetime

# A job whose worker has been silent this long is assumed dead and goes back in the queue.
STALE_AFTER_MINUTES = 10

# Jobs that can run for minutes: reading satellite scenes, running the models, reading PDFs. A worker in the "heavy" lane
# takes only these and a worker in the "light" lane takes everything else, so a slow scene never holds up an email.
# "all" (the default) is one worker doing both, as before.
HEAVY_TYPES = (
    "satellite_observe",
    "satellite_composite",
    "monthly_monitoring",
    "satellite_waste_scan",
    "ingest_document",
    "extract_graph",
)
# People are waiting for these, so whatever worker is free takes them before anything else that is due.
URGENT_TYPES = ("send_email", "send_whatsapp")
LANES = ("all", "light", "heavy")


@dataclass(frozen=True)
class Job:
    id: int
    type: str
    payload: dict
    attempts: int
    max_attempts: int
    # When this worker claimed the job. Finishing it is allowed only while that claim still stands, so a worker that was
    # slow (and whose job was handed to another worker meanwhile) cannot overwrite the new worker's result.
    locked_at: datetime | None = None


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

    async def claim(self, lane: str = "all") -> Job | None:
        """Takes the next job that is due in this lane, marks it running, and counts the attempt. None when nothing is
        due. Emails and WhatsApp updates go first; otherwise the oldest."""
        if lane not in LANES:
            raise ValueError(f"Unknown lane {lane!r}: use one of {', '.join(LANES)}.")
        row = await self.db.fetchrow(
            """update jobs set status = 'running', locked_at = now(), attempts = attempts + 1
               where id = (select id from jobs
                           where status = 'queued' and run_after <= now()
                             and ($3::text = 'all' or ($3::text = 'heavy') = (type = any($1::text[])))
                           order by (type = any($2::text[])) desc, run_after, id
                           limit 1 for update skip locked)
               returning id, type, payload, attempts, max_attempts, locked_at""",
            list(HEAVY_TYPES),
            list(URGENT_TYPES),
            lane,
        )
        return Job(**row) if row else None

    # The three ways a running job ends. Each only acts on a job that is still running and, when `claim` (the job's
    # locked_at) is given, still held by the worker that claimed it.
    async def succeed(self, job_id: int, result: dict | None, claim: datetime | None = None) -> None:
        await self.db.execute(
            """update jobs set status = 'succeeded', locked_at = null, result = $2, error = null,
                      finished_at = now()
               where id = $1 and status = 'running' and ($3::timestamptz is null or locked_at = $3)""",
            job_id,
            result,
            claim,
        )

    async def retry_later(self, job_id: int, error: str, delay_seconds: float, claim: datetime | None = None) -> None:
        await self.db.execute(
            """update jobs set status = 'queued', locked_at = null, error = $2,
                      run_after = now() + make_interval(secs => $3)
               where id = $1 and status = 'running' and ($4::timestamptz is null or locked_at = $4)""",
            job_id,
            error,
            delay_seconds,
            claim,
        )

    async def fail(self, job_id: int, error: str, claim: datetime | None = None) -> None:
        await self.db.execute(
            """update jobs set status = 'failed', locked_at = null, error = $2, finished_at = now()
               where id = $1 and status = 'running' and ($3::timestamptz is null or locked_at = $3)""",
            job_id,
            error,
            claim,
        )

    async def requeue_stale(self) -> int:
        """Recovers jobs whose worker died while running them. Returns how many went back in the queue.

        A job that has already used all its attempts is failed instead, not queued again: otherwise a job that kills
        the worker every time (for example one that runs it out of memory) would loop for ever.
        """
        await self.db.execute(
            """update jobs set status = 'failed', locked_at = null, finished_at = now(),
                      error = 'The worker stopped while running this job, and it has used all its attempts.'
               where status = 'running' and locked_at < now() - make_interval(mins => $1)
                 and attempts >= max_attempts""",
            STALE_AFTER_MINUTES,
        )
        rows = await self.db.fetch(
            """update jobs set status = 'queued', locked_at = null,
                      error = 'The worker stopped before finishing this job.'
               where status = 'running' and locked_at < now() - make_interval(mins => $1) returning id""",
            STALE_AFTER_MINUTES,
        )
        return len(rows)
