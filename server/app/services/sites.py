"""Water bodies: adding one from a drawn outline, deciding what it needs, and its planned budget (§2b)."""

from uuid import UUID

import asyncpg

from app.core.errors import Conflict, Invalid, NotFound
from app.core.permissions import can
from app.repositories.sites import SitesRepository
from app.schemas.sites import BudgetIn, DecisionIn, DecisionRevokeIn, SiteBudgetOut, SiteCreateIn, SiteOut, SiteUpdateIn
from app.schemas.team import Member
from app.services import geo, notify
from app.services.workflow import need_text

PHOTO_KINDS = ("baseline",)
SMALL_LAKE_NOTE = (
    "Added to the register. Under one hectare, so field evidence is needed instead of a satellite comparison."
)
NEW_LAKE_NOTE = "Added to the register. Waiting for its first satellite comparison."


class SitesService:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    async def list(self) -> list[SiteOut]:
        return await SitesRepository(self.pool).all()

    async def get(self, site_id: str) -> SiteOut:
        site = await SitesRepository(self.pool).get(site_id)
        if site is None:
            raise NotFound("No such water body.")
        return site

    async def create(self, by: Member, data: SiteCreateIn) -> SiteOut:
        """The dialog's checks, repeated here: the browser gives quick feedback, this is the one that decides."""
        name = need_text(data.name, 2, "Enter the name of the water body.", code="name_needed")
        location = need_text(data.location, 2, "For example Mirpur, Dhaka.", code="location_needed")
        polygon = geo.outline_polygon(data.outline, data.holes)
        planned = data.planned_budget or 0
        if planned < 0:
            raise Invalid("The budget cannot be negative.", code="budget_negative")

        repo = SitesRepository(self.pool)
        if await repo.name_taken(name):
            raise Conflict("A site with this name is already in the register.", code="name_taken")
        area_ha = await repo.area_ha(geo.to_wkt(polygon))
        if area_ha < geo.MIN_OUTLINE_HA:
            raise Invalid("The outline is too small. Zoom in and trace the water edge.", code="outline_too_small")
        baseline = UUID(data.baseline_media_id) if data.baseline_media_id else None
        if baseline and await repo.media_kind(baseline) not in PHOTO_KINDS:
            raise Invalid("The baseline photo was not found. Upload it again.", code="photo_missing")

        centre, bbox = geo.centre_and_box(data.outline)
        small = area_ha < geo.SATELLITE_MIN_HA
        status = data.status or ("insufficient_data" if small else "needs_review")
        note = (data.review_note or "").strip() or (SMALL_LAKE_NOTE if small else NEW_LAKE_NOTE)
        # Only the manager may set a budget here (budget.edit); anyone else's value is ignored, as the dialog does.
        keeps_budget = can(by.app_role, "budget.edit") and planned > 0

        try:
            async with self.pool.acquire() as connection, connection.transaction():
                sites = SitesRepository(connection)
                base = geo.slugify(name)
                site_id, n = base, 1
                while await sites.id_taken(site_id):
                    n += 1
                    site_id = f"{base}-{n}"
                await sites.insert(
                    site_id=site_id,
                    wkt=geo.to_wkt(polygon),
                    area_ha=area_ha,
                    centre=centre,
                    name=name,
                    name_bn=(data.name_bn or "").strip() or None,
                    location=location,
                    type=data.type,
                    authority=data.authority,
                    bbox=bbox,
                    image_box=geo.image_box(bbox),
                    base_status=status,
                    review_note=note,
                    boundary_source=f"Drawn in TerraLink by {by.name}",
                    baseline_media_id=baseline,
                    created_by=by.id,
                )
                if baseline:
                    await sites.attach_media(baseline, "sites", site_id)
                if keeps_budget:
                    before = await sites.planned_for_update(site_id)
                    await sites.set_planned(site_id, planned, by.id, "Planned budget when the lake was added", before)
        except asyncpg.UniqueViolationError as error:  # two people adding the same name at once
            raise Conflict("A site with this name is already in the register.", code="name_taken") from error
        return await self.get(site_id)

    async def decide(self, by: Member, site_id: str, data: DecisionIn) -> SiteOut:
        note = need_text(data.note, 1, "Add a short note explaining the decision.", code="note_needed")
        async with self.pool.acquire() as connection, connection.transaction():
            sites = SitesRepository(connection)
            if not await sites.exists(site_id):
                raise NotFound("No such water body.")
            # Remember the comparison the decision was made on, so a newer one can supersede it (§2a).
            await sites.add_decision(site_id, data.status, note, by.id, await sites.latest_comparison_id(site_id))
        return await self.get(site_id)

    async def update(self, by: Member, site_id: str, data: SiteUpdateIn) -> SiteOut:
        """Corrects a lake the manager added: its name, local name, place, kind, authority or note. The five reference
        lakes are fixed (the app draws them from its own data), and an outline cannot be changed once drawn."""
        changes = {key: getattr(data, key) for key in data.model_fields_set if getattr(data, key) is not None}
        if not changes:
            raise Invalid("Nothing to change.", code="nothing_to_change")
        async with self.pool.acquire() as connection, connection.transaction():
            sites = SitesRepository(connection)
            row = await sites.lock_basics(site_id)
            if row is None:
                raise NotFound("No such water body.")
            if not row["is_custom"]:
                raise Conflict(
                    "The five reference lakes are fixed. Only lakes you added can be edited.", code="site_fixed"
                )
            if "name" in changes:
                changes["name"] = need_text(changes["name"], 2, "Enter the name of the water body.", code="name_needed")
                if await sites.name_taken(changes["name"], except_id=site_id):
                    raise Conflict("A site with this name is already in the register.", code="name_taken")
            if "location" in changes:
                changes["location"] = need_text(
                    changes["location"], 2, "For example Mirpur, Dhaka.", code="location_needed"
                )
            for key in ("name_bn", "review_note"):
                if key in changes:
                    changes[key] = changes[key].strip() or None
            try:
                await sites.update(site_id, changes)
            except asyncpg.UniqueViolationError as error:  # two edits to the same name at once
                raise Conflict("A site with this name is already in the register.", code="name_taken") from error
        return await self.get(site_id)

    async def revoke_decision(self, by: Member, site_id: str, data: DecisionRevokeIn) -> SiteOut:
        """Undoes the manager's latest decision about a lake (a wrong click). The history keeps who, when and why; the
        lake returns to the decision before it, or to what its measurements and reports say."""
        reason = need_text(data.reason, 3, "Say why the decision is being withdrawn.", code="reason_needed")
        async with self.pool.acquire() as connection, connection.transaction():
            sites = SitesRepository(connection)
            if await sites.lock_basics(site_id) is None:
                raise NotFound("No such water body.")
            if await sites.revoke_latest_decision(site_id, by.id, reason) is None:
                raise Conflict("This lake has no decision to withdraw.", code="no_decision")
        return await self.get(site_id)

    async def set_budget(self, by: Member, site_id: str, data: BudgetIn) -> SiteBudgetOut:
        if data.planned < 0:
            raise Invalid("The budget cannot be negative.", code="budget_negative")
        async with self.pool.acquire() as connection, connection.transaction():
            sites = SitesRepository(connection)
            if not await sites.exists(site_id):
                raise NotFound("No such water body.")
            before = await sites.planned_for_update(site_id)
            position = await sites.budget_row(site_id)
            if before != data.planned:
                await sites.set_planned(site_id, data.planned, by.id, (data.reason or "").strip() or None, before)
            row = await sites.budget_row(site_id)
            # Lowering the plan below what is already spent crosses it too (BACKEND_PLAN.md §2a).
            await notify.overspend(connection, site_id, position, row)
        return SiteBudgetOut(**row)
