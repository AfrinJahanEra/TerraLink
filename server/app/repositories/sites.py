from uuid import UUID

from app.schemas.sites import DecisionOut, SiteOut

SELECT_SITES = """
select v.id, v.name, v.name_bn, v.location, v.type, v.authority, v.area_ha::float8 as area_ha, v.status, v.public_group,
       v.open_reports::int as open_reports, v.review_note, v.boundary_source, v.boundary_verified, v.is_custom,
       v.planned_budget::float8 as planned_budget, v.bbox, v.image_box,
       ST_Y(v.center) as lat, ST_X(v.center) as lon, ST_AsGeoJSON(v.boundary)::json as geojson,
       d.status as decision_status, d.reason as decision_note, d.decided_at, m.name as decided_by
from v_sites v
left join lateral (
  select * from site_decisions x where x.site_id = v.id order by x.decided_at desc, x.id desc limit 1
) d on v.decision_stands
left join team_members m on m.id = d.decided_by
"""


def to_site(row) -> SiteOut:
    rings = row["geojson"]["coordinates"]
    flip = lambda ring: [[lat, lon] for lon, lat in ring]  # noqa: E731  (GeoJSON is lon, lat; the app uses lat, lon)
    decision = None
    if row["decision_status"]:
        decision = DecisionOut(
            status=row["decision_status"],
            note=row["decision_note"],
            decided_by=row["decided_by"],
            decided_at=row["decided_at"],
        )
    return SiteOut(
        **{k: row[k] for k in (
            "id", "name", "name_bn", "location", "type", "authority", "area_ha", "status", "public_group", "open_reports",
            "review_note", "boundary_source", "boundary_verified", "is_custom", "planned_budget", "bbox", "image_box",
        )},
        center=[row["lat"], row["lon"]],
        outline=flip(rings[0][:-1]),
        holes=[flip(ring[:-1]) for ring in rings[1:]],
        decision=decision,
    )  # fmt: skip


class SitesRepository:
    """Reads and writes sites, their budgets and their decisions. `db` is a Pool or, inside a transaction, a Connection."""

    def __init__(self, db):
        self.db = db

    async def all(self) -> list[SiteOut]:
        return [to_site(row) for row in await self.db.fetch(SELECT_SITES + " order by lower(v.name)")]

    async def get(self, site_id: str) -> SiteOut | None:
        row = await self.db.fetchrow(SELECT_SITES + " where v.id = $1", site_id)
        return to_site(row) if row else None

    async def exists(self, site_id: str) -> bool:
        return bool(await self.db.fetchval("select 1 from sites where id = $1", site_id))

    async def name_taken(self, name: str, *, except_id: str | None = None) -> bool:
        return bool(
            await self.db.fetchval(
                "select 1 from sites where lower(name) = lower($1) and ($2::text is null or id <> $2)", name, except_id
            )
        )

    async def lock_basics(self, site_id: str):
        """The lake's own row, locked, with whether the manager added it (the five reference lakes are fixed)."""
        return await self.db.fetchrow("select id, is_custom from sites where id = $1 for update", site_id)

    async def update(self, site_id: str, changes: dict) -> None:
        sets, args = [], [site_id]
        for column in ("name", "name_bn", "location", "type", "authority", "review_note"):
            if column in changes:
                args.append(changes[column])
                sets.append(f"{column} = ${len(args)}")
        if sets:
            await self.db.execute(f"update sites set {', '.join(sets)} where id = $1", *args)

    async def revoke_latest_decision(self, site_id: str, by: UUID, reason: str):
        """Withdraws the lake's current decision. It stays in the history. None when there is none to withdraw."""
        return await self.db.fetchrow(
            """update site_decisions set revoked_at = now(), revoked_by = $2, revoke_reason = $3
               where id = (select id from site_decisions where site_id = $1 and revoked_at is null
                           order by decided_at desc, id desc limit 1)
               returning id, status""",
            site_id, by, reason,
        )  # fmt: skip

    async def id_taken(self, site_id: str) -> bool:
        return await self.exists(site_id)

    async def area_ha(self, wkt: str) -> float:
        return float(await self.db.fetchval("select ST_Area(ST_GeogFromText($1)) / 10000", wkt))

    async def insert(self, *, site_id: str, wkt: str, area_ha: float, centre: list[float], **values) -> None:
        await self.db.execute(
            """insert into sites (id, name, name_bn, location, type, authority, area_ha, boundary, center, bbox, image_box,
                                  base_status, review_note, boundary_source, boundary_verified, is_custom,
                                  baseline_media_id, created_by)
               values ($1, $2, $3, $4, $5, $6, $7, ST_GeomFromText($8, 4326), ST_SetSRID(ST_MakePoint($10, $9), 4326),
                       $11, $12, $13, $14, $15, false, true, $16, $17)""",
            site_id, values["name"], values["name_bn"], values["location"], values["type"], values["authority"],
            round(area_ha, 2), wkt, centre[0], centre[1], values["bbox"], values["image_box"], values["base_status"],
            values["review_note"], values["boundary_source"], values["baseline_media_id"], values["created_by"],
        )  # fmt: skip

    async def media_kind(self, media_id: UUID) -> str | None:
        return await self.db.fetchval("select kind from media where id = $1 and attached_at is null", media_id)

    async def attach_media(self, media_id: UUID, table: str, record_id: str) -> None:
        await self.db.execute(
            "update media set linked_table = $2, linked_id = $3, attached_at = now() where id = $1",
            media_id,
            table,
            record_id,
        )

    async def planned_for_update(self, site_id: str) -> float:
        """The lake's planned budget, locked, so two edits (or an edit and an approval) cannot both read the old value."""
        await self.db.execute("insert into site_budgets (site_id) values ($1) on conflict do nothing", site_id)
        return float(await self.db.fetchval("select planned from site_budgets where site_id = $1 for update", site_id))

    async def set_planned(
        self,
        site_id: str,
        planned: float,
        by: UUID,
        reason: str | None,
        before: float,
        *,
        kind: str = "plan_edit",
        expense_id: str | None = None,
    ) -> None:
        await self.db.execute(
            "update site_budgets set planned = $2, updated_by = $3, updated_at = now() where site_id = $1",
            site_id,
            planned,
            by,
        )
        await self.db.execute(
            """insert into site_budget_changes (site_id, kind, amount_before, amount_after, reason, by_member_id, expense_id)
               values ($1, $6, $2, $3, $4, $5, $7)""",
            site_id, before, planned, reason, by, kind, expense_id,
        )  # fmt: skip

    async def budget_row(self, site_id: str):
        return await self.db.fetchrow(
            "select site_id, planned::float8, actual::float8, remaining::float8, over_budget from v_site_budgets where site_id = $1",
            site_id,
        )

    async def latest_comparison_id(self, site_id: str) -> str | None:
        return await self.db.fetchval(
            "select id from comparisons where site_id = $1 order by saved_at desc, id desc limit 1", site_id
        )

    async def add_decision(self, site_id: str, status: str, note: str, by: UUID, comparison_id: str | None) -> None:
        await self.db.execute(
            "insert into site_decisions (site_id, status, reason, decided_by, comparison_id) values ($1, $2, $3, $4, $5)",
            site_id, status, note, by, comparison_id,
        )  # fmt: skip
