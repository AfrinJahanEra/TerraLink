import json
from uuid import UUID


class MediaRepository:
    """The `media` rows (what and where a stored file is) and the detector's `waste_analyses`."""

    def __init__(self, db):
        self.db = db

    async def insert(self, media_id: UUID, *, bucket: str, path: str, kind: str, mime: str, size: int, sha256: str,
                     width: int, height: int, exif_lat, exif_lon, uploaded_by) -> None:  # fmt: skip
        await self.db.execute(
            """insert into media (id, bucket, path, kind, mime, bytes, sha256, width, height, exif_lat, exif_lon,
                                  uploaded_by)
               values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)""",
            media_id, bucket, path, kind, mime, size, sha256, width, height, exif_lat, exif_lon, uploaded_by,
        )  # fmt: skip

    async def add_analysis(self, media_id: UUID, result: dict, annotated_id: UUID | None) -> None:
        await self.db.execute(
            """insert into waste_analyses (media_id, model, model_version, has_waste, score, detections, coverage,
                                           severity, types, summary, recommendation, annotated_media_id)
               values ($1, $2, $3, $4, $5, $6::jsonb, $7, $8, $9, $10, $11, $12)""",
            media_id, result["model"], result["modelVersion"], result["hasWaste"], result["confidence"],
            json.dumps(result["detections"]), result["coverage"] / 100, result["severity"], result["types"],
            result["summary"], result["recommendation"], annotated_id,
        )  # fmt: skip

    async def get(self, media_id: UUID):
        return await self.db.fetchrow(
            "select id, bucket, path, kind, mime, uploaded_by, linked_table, linked_id, attached_at from media where id = $1",
            media_id,
        )

    async def public_ok(self, media_id: UUID) -> bool:
        """Report photos (and their marked-up copies) are public once their report is, and while they wait to be used."""
        return bool(
            await self.db.fetchval(
                """select 1 from media m
                   where m.id = $1 and m.kind in ('report', 'annotated')
                     and (m.attached_at is null
                          or (m.linked_table = 'community_reports'
                              and exists (select 1 from community_reports r
                                          where r.id = m.linked_id and r.status <> 'rejected')))""",
                media_id,
            )
        )

    async def coordinator_ok(self, media_id: UUID, member_id: UUID) -> bool:
        """A coordinator's own uploads, proof photos on their tasks, and receipts on their expenses."""
        return bool(
            await self.db.fetchval(
                """select 1 from media m
                   where m.id = $1
                     and (m.uploaded_by = $2
                          or (m.linked_table = 'task_submissions'
                              and exists (select 1 from task_submissions s join tasks t on t.id = s.task_id
                                          where s.id::text = m.linked_id and t.assignee_id = $2))
                          or (m.linked_table = 'expenses'
                              and exists (select 1 from expenses e left join tasks t on t.id = e.task_id
                                          where e.id = m.linked_id and (t.assignee_id = $2 or e.created_by = $2))))""",
                media_id, member_id,
            )
        )  # fmt: skip

    async def analyses_for(self, report_ids: list[str]) -> dict[str, list[dict]]:
        """The scan of each report's photos, by report, in the order the photos were taken."""
        rows = await self.db.fetch(
            """select m.linked_id as report_id, m.id as photo_id, wa.annotated_media_id, wa.model, wa.model_version,
                      wa.has_waste, wa.score, wa.detections, wa.coverage, wa.severity, wa.types, wa.summary,
                      wa.recommendation, wa.created_at
               from media m join waste_analyses wa on wa.media_id = m.id
               where m.linked_table = 'community_reports' and m.linked_id = any($1) and m.kind = 'report'
               order by m.created_at, m.id""",
            report_ids,
        )
        grouped: dict[str, list[dict]] = {}
        for row in rows:
            grouped.setdefault(row["report_id"], []).append(dict(row))
        return grouped
