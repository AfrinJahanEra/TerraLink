from datetime import datetime
from uuid import UUID

SECTION_COLUMNS = """id, title, group_name as "group", position, body, draft_body, visible, published_at, updated_at,
                     (draft_body is not null) as has_draft"""
TEAM_COLUMNS = """id, name, role, email,
                  case when photo is null then null else extract(epoch from updated_at)::bigint end as photo_version"""

# Counts only, here and in ACTIVITY_SQL: no names, no amounts of money, no text anyone wrote.
STATS_SQL = """
select
  (select count(*) from sites) as sites,
  (select count(*) from community_reports where status <> 'rejected') as reports,
  (select count(*) from community_reports where status = 'verified') as reports_verified,
  (select count(*) from tasks where status <> 'cancelled') as tasks,
  (select count(*) from tasks where status = 'completed') as tasks_completed,
  (select count(*) from comparisons) as comparisons,
  (select count(*) from satellite_observations) as satellite_observations,
  (select count(*) from waste_analyses) as waste_scans,
  (select count(*) from volunteer_profiles where status = 'approved') as volunteers,
  (select count(*) from documents where status = 'ready') as documents
"""

# How many of each happened in each week from $1 (a Monday, week 0) up to but not including $2. The same records count here
# as in STATS_SQL: a rejected report and a cancelled task are left out of both.
ACTIVITY_SQL = """
select series, floor(extract(epoch from happened - $1::timestamptz) / 604800)::int as week, count(*) as total
from (
  select 'reports' as series, created_at as happened from community_reports where status <> 'rejected'
  union all select 'tasks_created', created_at from tasks where status <> 'cancelled'
  union all select 'tasks_completed', completed_at from tasks where status = 'completed'
  union all select 'expenses', created_at from expenses
) as moments
where happened >= $1::timestamptz and happened < $2::timestamptz
group by 1, 2
"""


class DocsRepository:
    """Reads and writes docs_settings, docs_sections and docs_team. SQL lives here and nowhere else.

    `db` is an asyncpg Pool, or a Connection when the caller wants several steps in one transaction."""

    def __init__(self, db):
        self.db = db

    # --- settings ----------------------------------------------------------------------------------------------------

    async def settings(self):
        return await self.db.fetchrow("select enabled, visible_from, visible_until, updated_at from docs_settings")

    async def save_settings(
        self, member_id: UUID, enabled: bool, visible_from: datetime | None, visible_until: datetime | None
    ):
        return await self.db.fetchrow(
            """update docs_settings set enabled = $2, visible_from = $3, visible_until = $4, updated_by = $1, updated_at = now()
               returning enabled, visible_from, visible_until, updated_at""",
            member_id,
            enabled,
            visible_from,
            visible_until,
        )

    # --- sections ----------------------------------------------------------------------------------------------------

    async def section_count(self) -> int:
        return await self.db.fetchval("select count(*) from docs_sections")

    async def insert_defaults(self, rows: list[tuple[str, str, str, int, str]]) -> None:
        """The starting sections: (id, title, group, position, body). Already published; ones that exist are left alone."""
        await self.db.execute(
            """insert into docs_sections (id, title, group_name, position, body, published_at)
               select id, title, grp, pos, body, now()
               from unnest($1::text[], $2::text[], $3::text[], $4::int[], $5::text[]) as d(id, title, grp, pos, body)
               on conflict (id) do nothing""",
            [row[0] for row in rows],
            [row[1] for row in rows],
            [row[2] for row in rows],
            [row[3] for row in rows],
            [row[4] for row in rows],
        )

    async def section_texts(self) -> list:
        return await self.db.fetch("select id, title, body, draft_body from docs_sections")

    async def refresh_defaults(self, rows: list[tuple[str, str, str, str, str]]) -> None:
        """Moves sections that still hold an older default text to the current one: (id, title, body, old title, old body).
        A section whose text changed or that gained a draft since it was read is left alone, so an admin's edit is never lost.
        Who changed it last stays as it was."""
        await self.db.execute(
            """update docs_sections d set title = n.title, body = n.body, updated_at = now()
               from unnest($1::text[], $2::text[], $3::text[], $4::text[], $5::text[])
                    as n(id, title, body, old_title, old_body)
               where d.id = n.id and d.title = n.old_title and d.body = n.old_body and d.draft_body is null""",
            [row[0] for row in rows],
            [row[1] for row in rows],
            [row[2] for row in rows],
            [row[3] for row in rows],
            [row[4] for row in rows],
        )

    async def sections(self, *, published_only: bool) -> list:
        # The public sees a section only when it is switched on and has been published at least once.
        where = "where visible and published_at is not null" if published_only else ""
        return await self.db.fetch(
            f"select {SECTION_COLUMNS} from docs_sections {where} order by group_name, position, id"
        )  # 'pitch' sorts before 'technical', so the pitch deck comes first

    async def section(self, section_id: str):
        return await self.db.fetchrow(f"select {SECTION_COLUMNS} from docs_sections where id = $1", section_id)

    async def group_ids(self, group: str) -> list[str]:
        rows = await self.db.fetch("select id from docs_sections where group_name = $1 order by position, id", group)
        return [row["id"] for row in rows]

    async def insert_section(self, member_id: UUID, section_id: str, title: str, group: str, position: int):
        return await self.db.fetchrow(
            f"""insert into docs_sections (id, title, group_name, position, body, draft_body, updated_by)
                values ($2, $3, $4, $5, '', null, $1) returning {SECTION_COLUMNS}""",
            member_id,
            section_id,
            title,
            group,
            position,
        )

    async def patch_section(
        self, member_id: UUID, section_id: str, title: str | None, visible: bool | None, draft_body: str | None
    ):
        return await self.db.fetchrow(
            f"""update docs_sections set
                  title = coalesce($3, title), visible = coalesce($4, visible), draft_body = coalesce($5, draft_body),
                  updated_by = $1, updated_at = now()
                where id = $2 returning {SECTION_COLUMNS}""",
            member_id,
            section_id,
            title,
            visible,
            draft_body,
        )

    async def publish_section(self, member_id: UUID, section_id: str):
        """What the public reads becomes the draft, if there is one. Publishing with no draft changes nothing."""
        return await self.db.fetchrow(
            f"""update docs_sections set body = coalesce(draft_body, body), draft_body = null,
                  published_at = now(), updated_by = $1, updated_at = now()
                where id = $2 returning {SECTION_COLUMNS}""",
            member_id,
            section_id,
        )

    async def discard_draft(self, member_id: UUID, section_id: str):
        return await self.db.fetchrow(
            f"""update docs_sections set draft_body = null, updated_by = $1, updated_at = now()
                where id = $2 returning {SECTION_COLUMNS}""",
            member_id,
            section_id,
        )

    async def set_positions(self, ids: list[str]) -> None:
        """Numbers the sections 0, 1, 2... in the order given, in one statement so a reader never sees half an order."""
        await self.db.execute(
            """update docs_sections set position = d.pos
               from unnest($1::text[], $2::int[]) as d(id, pos) where docs_sections.id = d.id""",
            ids,
            list(range(len(ids))),
        )

    async def delete_section(self, section_id: str) -> bool:
        return (await self.db.execute("delete from docs_sections where id = $1", section_id)) == "DELETE 1"

    # --- team --------------------------------------------------------------------------------------------------------

    async def team(self) -> list:
        return await self.db.fetch(f"select {TEAM_COLUMNS} from docs_team order by position, created_at, id")

    async def team_member(self, member_id: UUID):
        return await self.db.fetchrow(f"select {TEAM_COLUMNS} from docs_team where id = $1", member_id)

    async def insert_team(self, by: UUID, name: str, role: str, email: str):
        return await self.db.fetchrow(
            f"""insert into docs_team (name, role, email, position, updated_by)
                values ($2, $3, $4, (select coalesce(max(position) + 1, 0) from docs_team), $1)
                returning {TEAM_COLUMNS}""",
            by,
            name,
            role,
            email,
        )

    async def patch_team(self, by: UUID, member_id: UUID, name: str | None, role: str | None, email: str | None):
        return await self.db.fetchrow(
            f"""update docs_team set name = coalesce($3, name), role = coalesce($4, role), email = coalesce($5, email),
                  updated_by = $1, updated_at = now()
                where id = $2 returning {TEAM_COLUMNS}""",
            by,
            member_id,
            name,
            role,
            email,
        )

    async def set_photo(self, by: UUID, member_id: UUID, photo: bytes):
        return await self.db.fetchrow(
            f"""update docs_team set photo = $3, updated_by = $1, updated_at = now()
                where id = $2 returning {TEAM_COLUMNS}""",
            by,
            member_id,
            photo,
        )

    async def photo(self, member_id: UUID) -> bytes | None:
        return await self.db.fetchval("select photo from docs_team where id = $1", member_id)

    async def delete_team(self, member_id: UUID) -> bool:
        return (await self.db.execute("delete from docs_team where id = $1", member_id)) == "DELETE 1"

    # --- the numbers -------------------------------------------------------------------------------------------------

    async def stats(self) -> dict[str, int]:
        row = await self.db.fetchrow(STATS_SQL)
        return {key: int(value) for key, value in row.items()}

    async def activity(self, start: datetime, stop: datetime) -> dict[tuple[str, int], int]:
        """Counts by (series, week number from `start`). A week with nothing in it has no entry."""
        rows = await self.db.fetch(ACTIVITY_SQL, start, stop)
        return {(row["series"], row["week"]): row["total"] for row in rows}
