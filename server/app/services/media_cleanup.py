"""Removes photos nobody attached to anything (BACKEND_PLAN.md §2a, §8).

A resident's photo is uploaded and scanned before the report is sent, so a photo can be left behind when someone abandons
the form. A day later it is deleted, file and record, so the public bucket does not fill up with unused pictures.
The file goes first: a record is only deleted once its file is gone, so a failure never leaves an orphaned file."""

from collections.abc import Awaitable, Callable
from datetime import timedelta

# Only photos people upload. Satellite images, PDFs, guides and baselines are made by us and are never "unattached".
# (The marked-up copy of a photo is made by us, and is removed together with its photo.)
USER_UPLOADS = ("report", "completion", "receipt")
KEEP_FOR = timedelta(hours=24)

RemoveFiles = Callable[[str, list[str]], Awaitable[list[str]]]
"""(bucket, paths) -> the paths that were removed. Anything not returned is kept and tried again tomorrow."""


async def purge_unattached(db, remove_files: RemoveFiles, *, keep_for: timedelta = KEEP_FOR) -> dict:
    """`db` is a Pool or a Connection. Returns how many photos were found and removed."""
    rows = await db.fetch(
        """select m.id, m.bucket, m.path from media m
           where m.attached_at is null and m.kind = any($1) and m.created_at < now() - $2::interval
           order by m.created_at""",
        list(USER_UPLOADS),
        keep_for,
    )
    # A scanned photo's marked-up copy is a file of its own, so it is removed too (the copy is "attached" to the report
    # once the report uses the photo, but while the photo is unused neither is).
    copies = await db.fetch(
        """select m.id, m.bucket, m.path from waste_analyses wa join media m on m.id = wa.annotated_media_id
           where wa.media_id = any($1)""",
        [row["id"] for row in rows],
    )
    removed = 0
    for bucket in sorted({row["bucket"] for row in [*rows, *copies]}):
        wanted = {row["path"]: row["id"] for row in [*rows, *copies] if row["bucket"] == bucket}
        gone = await remove_files(bucket, list(wanted))
        ids = [wanted[path] for path in gone if path in wanted]
        if not ids:
            continue
        photo_ids = [i for i in ids if i in {row["id"] for row in rows}]
        # The scan result goes with its photo; a copy that is gone but whose photo is kept just loses its pointer.
        await db.execute("delete from waste_analyses where media_id = any($1)", photo_ids)
        await db.execute("update waste_analyses set annotated_media_id = null where annotated_media_id = any($1)", ids)
        await db.execute("delete from media where id = any($1)", ids)
        removed += len(photo_ids)
    return {"found": len(rows), "removed": removed}
