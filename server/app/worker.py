"""The background worker: `python -m app.worker`. Runs jobs from the `jobs` table, one at a time per worker.

Satellite runs, waste scans, emails and scheduled monitoring all arrive here as jobs (BACKEND_PLAN.md §1). Each job type
has a handler in HANDLERS; later phases register theirs. A failing job is retried with a growing delay and marked failed
once it has used up its attempts. A job type nobody handles fails at once, since retrying cannot fix that."""

import asyncio
import logging
import signal
from collections.abc import Awaitable, Callable

from app.core.config import Settings, get_settings
from app.db.pool import create_pool
from app.integrations.dynamic_world import GeeDynamicWorldEstimator
from app.integrations.email import Mailer, SmtpMailer
from app.integrations.embeddings import GeminiEmbedder
from app.integrations.gemini_graph import GeminiGraphExtractor
from app.integrations.n8n import N8nWhatsApp
from app.integrations.storage import DiskStorage
from app.ml.satellite_waste import OnnxSatelliteWasteSegmenter
from app.repositories.jobs import Job, JobsRepository
from app.services import whatsapp
from app.services.delivery import deliver, queue_weekly_digest, remind_due_tasks, remind_meetings
from app.services.documents import DocumentsService
from app.services.media_cleanup import purge_unattached
from app.services.satellite import SatelliteService
from app.services.satellite_waste import SatelliteWasteService

log = logging.getLogger("terralink.worker")

Handler = Callable[[Job], Awaitable[dict | None]]

POLL_SECONDS = 2.0
BACKOFF_BASE_SECONDS = 10


async def ping(job: Job) -> dict:
    """A job that does nothing, to check the queue and the worker end to end."""
    return {"pong": job.payload}


HANDLERS: dict[str, Handler] = {"ping": ping}


def pool_handlers(
    pool,
    storage,
    settings: Settings | None = None,
    mailer: Mailer | None = None,
    whatsapp_sender: N8nWhatsApp | None = None,
) -> dict[str, Handler]:
    """Handlers that need the database. The timed ones (reminders, the weekly summary, the clean-up, the monthly check)
    are started by n8n through scheduler.start_job() (n8n/README.md), or by the host's cron; see docs/PHASE_2.md."""

    settings = settings or get_settings()
    mailer = mailer or SmtpMailer.from_settings(settings)
    whatsapp_sender = whatsapp_sender or N8nWhatsApp.from_settings(settings)

    async def purge_unattached_media(job: Job) -> dict:
        return await purge_unattached(pool, storage.remove)

    async def send_email(job: Job) -> dict:
        return await deliver(pool, mailer, settings, job)

    async def remind(job: Job) -> dict:
        return await remind_due_tasks(pool)

    async def meetings_today(job: Job) -> dict:
        return await remind_meetings(pool)

    async def weekly_digest(job: Job) -> dict:
        return await queue_weekly_digest(pool)

    async def send_whatsapp(job: Job) -> dict:
        return await whatsapp.deliver(pool, whatsapp_sender, job)

    docs = DocumentsService(
        pool, storage, GeminiEmbedder.from_settings(settings), None, min_similarity=settings.docs_min_similarity,
        graph=GeminiGraphExtractor.from_settings(settings), graph_enabled=settings.docs_graph_enabled,
    )  # fmt: skip

    async def ingest_document(job: Job) -> dict:
        return await docs.run_ingest_job(job)

    async def extract_graph(job: Job) -> dict:
        return await docs.run_graph_job(job)

    sat = SatelliteService(pool, storage, dw_estimator=GeeDynamicWorldEstimator.from_settings(settings))
    sat_waste = SatelliteWasteService(
        pool,
        OnnxSatelliteWasteSegmenter.from_settings(settings),
        min_pixels=settings.sat_waste_min_pixels,
        oil_threshold=settings.sat_waste_oil_threshold,
    )

    async def satellite_observe(job: Job) -> dict:
        return await sat.run_observation_job(job)

    async def monthly_monitoring(job: Job) -> dict:
        return await sat.run_monthly_monitoring(job)

    async def satellite_waste_scan(job: Job) -> dict:
        return await sat_waste.run_scan_job(job)

    return {
        "purge_unattached_media": purge_unattached_media,
        "send_email": send_email,
        "remind_due_tasks": remind,
        "remind_meetings": meetings_today,
        "weekly_digest": weekly_digest,
        "send_whatsapp": send_whatsapp,
        "satellite_observe": satellite_observe,
        "satellite_composite": satellite_observe,
        "monthly_monitoring": monthly_monitoring,
        "satellite_waste_scan": satellite_waste_scan,
        "ingest_document": ingest_document,
        "extract_graph": extract_graph,
    }


def backoff_seconds(attempts: int) -> float:
    """10 s after the first failure, 40 s after the second, 90 s after the third, ..."""
    return BACKOFF_BASE_SECONDS * attempts**2


async def run_one(pool, handlers: dict[str, Handler] | None = None, lane: str = "all") -> bool:
    """Claims and runs one due job from this lane. Returns False when the queue had nothing due there."""
    handlers = HANDLERS if handlers is None else handlers
    jobs = JobsRepository(pool)
    job = await jobs.claim(lane)
    if job is None:
        return False
    handler = handlers.get(job.type)
    if handler is None:
        await jobs.fail(job.id, f"No handler for job type '{job.type}'.", job.locked_at)
        log.error("job %s: no handler for type %s", job.id, job.type)
        return True
    try:
        result = await handler(job)
    except Exception as error:
        message = f"{type(error).__name__}: {error}"[:500]
        if job.attempts >= job.max_attempts:
            await jobs.fail(job.id, message, job.locked_at)
            log.error("job %s (%s) failed for good after %s attempts: %s", job.id, job.type, job.attempts, message)
        else:
            await jobs.retry_later(job.id, message, backoff_seconds(job.attempts), job.locked_at)
            log.warning("job %s (%s) failed, will retry: %s", job.id, job.type, message)
        return True
    await jobs.succeed(job.id, result, job.locked_at)
    log.info("job %s (%s) done", job.id, job.type)
    return True


async def run_forever(pool, stop: asyncio.Event, handlers: dict[str, Handler] | None = None, lane: str = "all") -> None:
    jobs = JobsRepository(pool)
    while not stop.is_set():
        revived = await jobs.requeue_stale()
        if revived:
            log.warning("put %s job(s) back in the queue: their worker had stopped", revived)
        if await run_one(pool, handlers, lane):
            continue  # more may be waiting: don't sleep
        try:
            await asyncio.wait_for(stop.wait(), timeout=POLL_SECONDS)
        except TimeoutError:
            pass


async def main(settings: Settings | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = settings or get_settings()
    pool = await create_pool(settings, max_size=4)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop.set)  # `docker stop` sends SIGTERM: finish the current job, then exit
    handlers = {**HANDLERS, **pool_handlers(pool, DiskStorage(settings.storage_dir), settings)}
    log.info("worker started (lane: %s); handling: %s", settings.worker_lane, ", ".join(sorted(handlers)))
    try:
        await run_forever(pool, stop, handlers, settings.worker_lane)
    finally:
        await pool.close()
        log.info("worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
