from uuid import UUID

from app.schemas.reports import Follower, HistoryEntry, MineOut, PublicReportOut, Reporter, StaffReportOut, TaskRef

PHOTOS = """coalesce((select jsonb_agg(m.id order by m.created_at, m.id) from media m
                       where m.linked_table = 'community_reports' and m.linked_id = r.id and m.kind = 'report'), '[]')"""

SELECT_STAFF = f"""
select r.id, r.site_id, s.name as site_name, r.category, r.description, r.observed_at, r.status, r.stage, r.resolved,
       ST_Y(r.location::geometry) as latitude, ST_X(r.location::geometry) as longitude,
       r.reporter_name, r.reporter_contact, r.reporter_email, r.submitted_via, e.name as entered_by,
       r.has_photo_evidence, r.created_at, {PHOTOS} as photo_ids,
       coalesce((select jsonb_agg(jsonb_build_object('id', t.id, 'title', t.title, 'status', t.status,
                                                     'resolution', t.resolution) order by t.created_at, t.id)
                 from tasks t where t.report_id = r.id), '[]') as tasks,
       coalesce((select jsonb_agg(jsonb_build_object('status', h.status, 'by', coalesce(hm.name, 'Reporter'),
                                                     'at', h.at, 'note', h.note) order by h.at, h.id)
                 from report_history h left join team_members hm on hm.id = h.by_member_id
                 where h.report_id = r.id), '[]') as history,
       c.possible_duplicate_of,
       coalesce((select jsonb_agg(jsonb_build_object('name', f.name, 'contact', f.contact, 'email', f.email,
                                                     'description', f.description, 'at', f.created_at)
                                  order by f.created_at, f.id)
                 from report_followers f where f.report_id = r.id), '[]') as followers
from v_reports r
join community_reports c on c.id = r.id
left join sites s on s.id = r.site_id
left join team_members e on e.id = r.entered_by
"""

SELECT_PUBLIC = f"""
select r.id, r.site_id, s.name as site_name, r.category, r.observed_at, r.stage,
       ST_Y(r.location::geometry) as latitude, ST_X(r.location::geometry) as longitude, {PHOTOS} as photo_ids
from v_reports r left join sites s on s.id = r.site_id
where r.status <> 'rejected'
"""


def to_staff(row) -> StaffReportOut:
    return StaffReportOut(
        **{k: row[k] for k in (
            "id", "site_id", "site_name", "category", "description", "observed_at", "status", "stage", "resolved",
            "latitude", "longitude", "submitted_via", "entered_by", "has_photo_evidence", "photo_ids", "created_at",
            "possible_duplicate_of",
        )},
        reporter=Reporter(name=row["reporter_name"], contact=row["reporter_contact"], email=row["reporter_email"]),
        tasks=[TaskRef(**task) for task in row["tasks"]],
        history=[HistoryEntry(**entry) for entry in row["history"]],
        followers=[Follower(**follower) for follower in row["followers"]],
    )  # fmt: skip


class ReportsRepository:
    """Reads and writes community reports. `db` is a Pool or, inside a transaction, a Connection."""

    def __init__(self, db):
        self.db = db

    async def staff_list(self) -> list[StaffReportOut]:
        rows = await self.db.fetch(
            SELECT_STAFF
            + """where c.merged_into is null
                 order by (r.status in ('pending', 'under_review')) desc, r.created_at desc, r.id desc"""
        )
        return [to_staff(row) for row in rows]

    async def staff_get(self, report_id: str) -> StaffReportOut | None:
        row = await self.db.fetchrow(SELECT_STAFF + " where r.id = $1", report_id)
        return to_staff(row) if row else None

    async def public_list(self) -> list[PublicReportOut]:
        rows = await self.db.fetch(SELECT_PUBLIC + " order by r.created_at desc, r.id desc")
        return [PublicReportOut(**row) for row in rows]

    async def public_get(self, report_id: str) -> PublicReportOut | None:
        row = await self.db.fetchrow(SELECT_PUBLIC + " and r.id = $1", report_id)
        return PublicReportOut(**row) if row else None

    async def mine(self, hashes: list[str]) -> list[MineOut]:
        rows = await self.db.fetch(
            """select r.id, r.stage,
                      (select h.note from report_history h
                       where h.report_id = r.id and h.by_member_id is not null and h.note is not null
                       order by h.at desc, h.id desc limit 1) as note
               from v_reports r join community_reports c on c.id = r.id
               where c.merged_into is null
                 and (r.tracking_token_hash = any($1)
                      or r.id in (select f.report_id from report_followers f where f.tracking_token_hash = any($1)))
               order by r.created_at desc""",
            hashes,
        )
        return [MineOut(**row) for row in rows]

    async def site_for_pin(self, lat: float, lon: float) -> tuple[str, str] | None:
        """The lake whose outline contains the pin (the smallest, where outlines overlap), or None: a location report."""
        row = await self.db.fetchrow(
            """select id, name from sites where ST_Covers(boundary, ST_SetSRID(ST_MakePoint($2, $1), 4326))
               order by area_ha limit 1""",
            lat, lon,
        )  # fmt: skip
        return (row["id"], row["name"]) if row else None

    async def photos(self, media_ids: list[UUID]):
        """The given photos that are still unattached report photos, with whether the scan found waste."""
        return await self.db.fetch(
            """select m.id, wa.has_waste from media m left join waste_analyses wa on wa.media_id = m.id
               where m.id = any($1) and m.kind = 'report' and m.attached_at is null""",
            media_ids,
        )

    async def insert(self, **v) -> str:
        return await self.db.fetchval(
            """insert into community_reports (site_id, category, description, location, observed_at, reporter_name,
                                              reporter_contact, reporter_email, submitted_via, entered_by,
                                              has_photo_evidence, tracking_token_hash, possible_duplicate_of)
               values ($1, $2, $3, ST_GeogFromText($4), $5, $6, $7, $8, $9, $10, $11, $12, $13) returning id""",
            v["site_id"], v["category"], v["description"], f"SRID=4326;POINT({v['lon']} {v['lat']})", v["observed_at"],
            v["reporter_name"], v["reporter_contact"], v["reporter_email"], v["submitted_via"], v["entered_by"],
            v["has_photo_evidence"], v["token_hash"], v.get("possible_duplicate_of"),
        )  # fmt: skip

    async def lock_photos(self, media_ids: list[UUID]) -> int:
        """Locks the given photos that are still unattached report photos and says how many that is. Run inside the
        transaction that attaches them: a second submit of the same photos waits here, then finds them taken."""
        rows = await self.db.fetch(
            """select id from media where id = any($1) and kind = 'report' and attached_at is null for update""",
            media_ids,
        )
        return len(rows)

    async def attach_photos(self, report_id: str, media_ids: list[UUID]) -> None:
        await self.db.execute(
            """update media set linked_table = 'community_reports', linked_id = $2, attached_at = now()
               where id = any($1)
                  or id in (select annotated_media_id from waste_analyses where media_id = any($1))""",
            media_ids, report_id,
        )  # fmt: skip

    async def add_history(self, report_id: str, status: str, by: UUID | None, note: str | None) -> None:
        await self.db.execute(
            "insert into report_history (report_id, status, by_member_id, note) values ($1, $2, $3, $4)",
            report_id, status, by, note,
        )  # fmt: skip

    async def lock(self, report_id: str):
        """The report's status and photo evidence flag, locked so two reviewers cannot both move it."""
        return await self.db.fetchrow(
            "select status, has_photo_evidence from community_reports where id = $1 for update", report_id
        )

    async def set_status(self, report_id: str, status: str) -> None:
        await self.db.execute("update community_reports set status = $2 where id = $1", report_id, status)

    async def field_check_done(self, report_id: str) -> bool:
        """A field-check task linked to the report has been completed."""
        return bool(
            await self.db.fetchval(
                "select 1 from tasks where report_id = $1 and status = 'completed' limit 1", report_id
            )
        )

    # --- duplicates --------------------------------------------------------------------------------------------------

    async def duplicate_target(self, report_id: str, lat: float | None = None, lon: float | None = None):
        """A report that others may be joined or merged into: its state, locked, and its distance in metres to a pin."""
        return await self.db.fetchrow(
            """select c.status, c.category, c.merged_into, c.has_photo_evidence, c.tracking_token_hash,
                      c.reporter_name, c.reporter_contact, c.reporter_email, c.description, c.created_at,
                      exists (select 1 from tasks t where t.report_id = c.id and t.status = 'completed'
                                and t.resolution ->> 'outcome' = 'resolved') as resolved,
                      exists (select 1 from tasks t where t.report_id = c.id and t.status <> 'cancelled') as has_tasks,
                      case when $2::float8 is null then null
                           else ST_Distance(c.location, ST_SetSRID(ST_MakePoint($3, $2), 4326)::geography) end as metres
               from community_reports c where c.id = $1 for update of c""",
            report_id, lat, lon,
        )  # fmt: skip

    async def exists_open(self, report_id: str) -> bool:
        return bool(
            await self.db.fetchval(
                "select 1 from community_reports where id = $1 and merged_into is null and status <> 'rejected'",
                report_id,
            )
        )

    async def stage(self, report_id: str):
        return await self.db.fetchrow(
            """select r.stage, r.site_id, s.name as site_name
               from v_reports r left join sites s on s.id = r.site_id where r.id = $1""",
            report_id,
        )

    async def add_follower(
        self, report_id: str, token_hash: str | None, name, contact, email, description=None, at=None
    ) -> None:
        """`at` is when they reported it: now for a photo added, the merged report's own time for a merge."""
        await self.db.execute(
            """insert into report_followers (report_id, tracking_token_hash, name, contact, email, description, created_at)
               values ($1, $2, $3, $4, $5, $6, coalesce($7, now()))""",
            report_id, token_hash, name, contact, email, description, at,
        )  # fmt: skip

    async def has_waste_photo(self, report_id: str) -> bool:
        """Whether the scan found waste in any photo of this report."""
        return await self.db.fetchval(
            """select exists (select 1 from media m join waste_analyses wa on wa.media_id = m.id
                              where m.linked_table = 'community_reports' and m.linked_id = $1 and wa.has_waste)""",
            report_id,
        )

    async def mark_photo_evidence(self, report_id: str) -> None:
        await self.db.execute("update community_reports set has_photo_evidence = true where id = $1", report_id)

    async def merge(self, report_id: str, into: str) -> None:
        """Moves the report's photos and followers to `into`, and closes the report as merged."""
        await self.db.execute(
            """update media set linked_id = $2
               where linked_table = 'community_reports' and linked_id = $1""",
            report_id, into,
        )  # fmt: skip
        await self.db.execute("update report_followers set report_id = $2 where report_id = $1", report_id, into)
        await self.db.execute(
            "update community_reports set status = 'rejected', merged_into = $2 where id = $1", report_id, into
        )
