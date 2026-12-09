"""The daily clean-up of photos nobody attached to anything."""

from uuid import uuid4

from app.core.config import Settings
from app.db.pool import create_pool
from app.integrations.storage import DiskStorage
from app.repositories.jobs import JobsRepository
from app.services.media_cleanup import purge_unattached
from app.worker import pool_handlers, run_one
from tests.db.conftest import URL


async def photo(db, *, age_hours, kind="report", attach=False, scanned=True):
    media_id = await db.fetchval(
        """insert into media (bucket, path, kind, mime, bytes, sha256, linked_table, linked_id, attached_at, created_at)
           values ('media', $1, $2, 'image/jpeg', 1000, $3, $4, $5, case when $6 then now() end,
                   now() - make_interval(hours => $7)) returning id""",
        f"test/{uuid4().hex}.jpg", kind, uuid4().hex * 2, "community_reports" if attach else None, "RPT-1" if attach else None,
        attach, age_hours,
    )  # fmt: skip
    if scanned and kind == "report":
        await db.execute(
            "insert into waste_analyses (media_id, model, model_version, has_waste, score) values ($1, 'test', '0', true, 0.9)",
            media_id,
        )
    return media_id


class Files:
    """Stands in for Storage: remembers what it was asked to remove, and can refuse."""

    def __init__(self, fail=False):
        self.fail, self.asked = fail, []

    async def __call__(self, bucket, paths):
        self.asked.append((bucket, list(paths)))
        return [] if self.fail else list(paths)


async def exists(db, media_id):
    return bool(await db.fetchval("select 1 from media where id = $1", media_id))


async def test_only_old_unattached_user_photos_are_removed(db):
    old = await photo(db, age_hours=30)
    old_receipt = await photo(db, age_hours=48, kind="receipt")
    recent = await photo(db, age_hours=2)
    attached = await photo(db, age_hours=72, attach=True)
    ours = await photo(db, age_hours=72, kind="sat_rgb")
    files = Files()
    result = await purge_unattached(db, files)
    assert result["removed"] >= 2 and result["found"] >= 2
    assert not await exists(db, old) and not await exists(db, old_receipt)
    assert await exists(db, recent) and await exists(db, attached) and await exists(db, ours)
    assert await db.fetchval("select count(*) from waste_analyses where media_id = $1", old) == 0
    asked = {path for _, paths in files.asked for path in paths}
    assert len(asked) >= 2 and all(path.startswith("test/") for path in asked)


async def test_a_record_stays_if_its_file_could_not_be_removed(db):
    old = await photo(db, age_hours=30)
    result = await purge_unattached(db, Files(fail=True))
    assert result["removed"] == 0 and result["found"] >= 1
    assert await exists(db, old)
    assert await db.fetchval("select count(*) from waste_analyses where media_id = $1", old) == 1


async def test_the_annotated_copy_goes_with_its_photo(db):
    old = await photo(db, age_hours=30)
    annotated = await photo(db, age_hours=30, kind="annotated", attach=True)
    await db.execute("update waste_analyses set annotated_media_id = $2 where media_id = $1", old, annotated)
    files = Files()
    await purge_unattached(db, files)
    assert not await exists(db, old) and not await exists(db, annotated)
    # The copy is a file of its own: it is asked for by name, not only forgotten in the database.
    assert sum(len(paths) for _, paths in files.asked) >= 2  # the photo's file and its copy's file


async def test_a_copy_whose_file_could_not_be_removed_keeps_its_row_so_it_is_tried_again(db):
    old = await photo(db, age_hours=30)
    annotated = await photo(db, age_hours=30, kind="annotated", attach=True)
    await db.execute("update waste_analyses set annotated_media_id = $2 where media_id = $1", old, annotated)
    copy_path = await db.fetchval("select path from media where id = $1", annotated)

    async def keeps_the_copy(bucket, paths):
        return [p for p in paths if p != copy_path]

    result = await purge_unattached(db, keeps_the_copy)
    assert result["removed"] == 1 and not await exists(db, old)
    assert await exists(db, annotated)  # its file is still on disk, so its record must stay


async def test_nothing_to_do_needs_no_storage_and_the_worker_job_succeeds(tmp_path):
    pool = await create_pool(Settings(_env_file=None, database_url=URL), max_size=2)
    try:
        await pool.execute("delete from jobs")
        # A clean database: nothing unattached is older than a day, so the job must succeed without touching storage.
        stale = "attached_at is null and kind in ('report', 'completion', 'receipt') and created_at < now() - interval '24 hours'"
        await pool.execute(f"delete from waste_analyses where media_id in (select id from media where {stale})")
        await pool.execute(f"delete from media where {stale}")
        job_id = await JobsRepository(pool).enqueue("purge_unattached_media")
        assert await run_one(pool, pool_handlers(pool, DiskStorage(tmp_path))) is True
        done = await pool.fetchrow("select status, result from jobs where id = $1", job_id)
        assert (done["status"], done["result"]) == ("succeeded", {"found": 0, "removed": 0})
    finally:
        await pool.execute("delete from jobs")
        await pool.close()
