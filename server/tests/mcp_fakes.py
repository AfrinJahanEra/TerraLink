"""Fakes for the MCP tests: a small team, access keys, lakes, tasks, money and waste checks, all in memory.

`running(monkeypatch)` gives a real app from create_app with the real /mcp route, auth, limits and tools. Only the
database is replaced: the access-key and team repositories, and the services the tools call. Tests talk to it with the
real MCP client over the app's ASGI interface, the way Claude Code or the MCP Inspector would.
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import Settings
from app.core.errors import NotFound
from app.schemas.access_keys import AccessKeyOwner
from app.schemas.expenses import BudgetSummary, LakeBudgetRow
from app.schemas.reports import StaffReportOut
from app.schemas.satellite import ComparisonOut, ObservationOut
from app.schemas.satellite_waste import SiteWasteOut, WasteDetectionOut
from app.schemas.sites import DecisionOut, SiteOut
from app.schemas.tasks import TaskOut
from app.schemas.team import Member
from app.services.access_keys import hash_key, new_key
from tests.helpers import SECRET

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
ORIGIN = "http://localhost:5173"

# What a resident wrote and who they are: none of it may ever leave through MCP (tests/test_mcp_privacy.py).
REPORTER_NAME = "Rahima Begum Private"
REPORTER_PHONE = "01712345678"
REPORTER_EMAIL = "rahima.private@example.org"
REPORT_TEXT = "Plastic dumped behind my house, call me on 01712345678"


def member(name: str, role: str | None, **overrides) -> Member:
    values = dict(
        id=uuid4(),
        auth_user_id=uuid4(),
        name=name,
        initials="".join(part[0] for part in name.split()[:2]),
        email=f"{name.split()[0].lower()}@example.org",
        job_title=role or "none",
        app_role=role,
        can_sign_in=True,
        deactivated=False,
        availability="available",
        capacity=None,
    )
    values.update(overrides)
    return Member(**values)


def site(site_id: str, name: str, **overrides) -> SiteOut:
    values = dict(
        id=site_id,
        name=name,
        name_bn=None,
        location="Dhaka",
        type="lake",
        authority=["RAJUK"],
        area_ha=40.123,
        center=[23.79, 90.41],
        bbox=[90.40, 23.78, 90.42, 23.80],
        image_box=None,
        outline=[[23.78, 90.40], [23.78, 90.42], [23.80, 90.42], [23.80, 90.40]],
        holes=[],
        status="needs_review",
        public_group="attention",
        open_reports=2,
        review_note="Check the north inlet.",
        boundary_source="geoBoundaries",
        boundary_verified=True,
        is_custom=False,
        planned_budget=500_000,
        decision=DecisionOut(status="confirmed", note="Real loss", decided_by="Nusrat Jahan", decided_at=NOW),
    )
    values.update(overrides)
    return SiteOut(**values)


def task(task_id: str, site_out: SiteOut, assignee: Member | None, **overrides) -> TaskOut:
    values = dict(
        id=task_id,
        title=f"Clean the shore ({task_id})",
        description="Internal note: gate code 4411",
        site_id=site_out.id,
        site_name=site_out.name,
        report_id=None,
        origin="manual",
        assignee_id=assignee.id if assignee else None,
        assignee=assignee.name if assignee else None,
        assignee_initials=assignee.initials if assignee else None,
        assigned_by="Nusrat Jahan",
        assigned_at=NOW,
        due_date=date(2026, 11, 20),
        priority="High",
        status="open",
        overdue=True,
        estimated_cost=20_000,
        extra_budget=0,
        budget=20_000,
        actual_cost=5_000,
        pending_cost=0,
        remaining_budget=15_000,
        blocked_reason=None,
        cancel_reason=None,
        notify_email=True,
        notify_calendar=False,
        resolution=None,
        last_return=None,
        completed_at=None,
        created_at=NOW,
        comments=[],
        activity=[],
        submissions=[],
        top_ups=[],
    )
    values.update(overrides)
    return TaskOut(**values)


def observation(site_id: str, when: datetime, water_m2: float) -> ObservationOut:
    return ObservationOut(
        id=uuid4(),
        site_id=site_id,
        scene_id=uuid4(),
        stac_id="S2B_TEST",
        acquired_at=when,
        method="ndwi",
        water_area_m2=water_m2,
        uncertainty_m2=3_000,
        valid_percent=98,
        quality="good",
        result={},
        created_at=when,
    )


@dataclass
class Store:
    """Everything the fakes read. Tests change it to set up a case (a key revoked, a member deactivated)."""

    members: dict[UUID, Member] = field(default_factory=dict)
    keys: dict[str, AccessKeyOwner] = field(default_factory=dict)
    sites: list[SiteOut] = field(default_factory=list)
    tasks: list[TaskOut] = field(default_factory=list)
    comparisons: dict[str, list[ComparisonOut]] = field(default_factory=dict)
    findings: dict[str, list[WasteDetectionOut]] = field(default_factory=dict)
    reports: dict[str, list[tuple[StaffReportOut, dict | None]]] = field(default_factory=dict)
    touched: list[UUID] = field(default_factory=list)

    def add(self, person: Member) -> Member:
        self.members[person.id] = person
        return person

    def key_for(self, person: Member, *, expires_at: datetime | None = None) -> str:
        key = new_key()
        self.keys[hash_key(key)] = AccessKeyOwner(
            key_id=uuid4(),
            member_id=person.id,
            scopes=["mcp:read"],
            expires_at=expires_at or datetime.now(UTC) + timedelta(days=90),
        )
        return key


class FakeKeysRepository:
    """AccessKeysRepository's reading half. Expired and revoked keys are simply not in the store."""

    def __init__(self, store: Store):
        self.store = store

    async def active_by_hash(self, key_hash: str) -> AccessKeyOwner | None:
        owner = self.store.keys.get(key_hash)
        return owner if owner and owner.expires_at > datetime.now(UTC) else None

    async def touch(self, key_id: UUID) -> None:
        self.store.touched.append(key_id)


class FakeTeam:
    def __init__(self, store: Store):
        self.store = store

    async def by_id(self, member_id: UUID, *, lock: bool = False) -> Member | None:
        return self.store.members.get(member_id)


class FakeSites:
    def __init__(self, store: Store):
        self.store = store

    async def list(self) -> list[SiteOut]:
        return list(self.store.sites)

    async def get(self, site_id: str) -> SiteOut:
        for one in self.store.sites:
            if one.id == site_id:
                return one
        raise NotFound("No such water body.")


class FakeTasks:
    def __init__(self, store: Store):
        self.store = store

    async def list(self, who: Member) -> list[TaskOut]:
        # The rule TasksService.list keeps: a coordinator sees only their own tasks.
        if who.app_role == "coordinator":
            return [one for one in self.store.tasks if one.assignee_id == who.id]
        return list(self.store.tasks)


class FakeExpenses:
    def __init__(self, store: Store):
        self.store = store

    async def summary(self) -> BudgetSummary:
        rows = []
        for one in self.store.sites:
            mine = [t for t in self.store.tasks if t.site_id == one.id]
            actual = sum(t.actual_cost for t in mine)
            rows.append(
                LakeBudgetRow(
                    site_id=one.id,
                    name=one.name,
                    location=one.location,
                    planned=one.planned_budget,
                    actual=actual,
                    remaining=one.planned_budget - actual,
                    over_budget=actual > one.planned_budget,
                    task_count=len(mine),
                )
            )
        total, spent = sum(r.planned for r in rows), sum(r.actual for r in rows)
        pending = sum(
            max(t.budget - t.actual_cost, 0) for t in self.store.tasks if t.status not in ("completed", "cancelled")
        )
        return BudgetSummary(
            total=total,
            spent=spent,
            pending=pending,
            remaining=total - spent,
            over_budget=spent > total,
            over_budget_count=sum(1 for r in rows if r.over_budget),
            lakes=rows,
        )


class FakeSatellite:
    def __init__(self, store: Store):
        self.store = store

    async def list_comparisons(self, site_id: str) -> list[ComparisonOut]:
        return list(self.store.comparisons.get(site_id, []))


class FakeWaste:
    def __init__(self, store: Store):
        self.store = store

    async def list_for_site(self, site_id: str, *, include_oil: bool = False) -> SiteWasteOut:
        found = [f for f in self.store.findings.get(site_id, []) if include_oil or f.waste_class != "oil"]
        return SiteWasteOut(site_id=site_id, findings=found, latest_summary=None)


class FakeReports:
    def __init__(self, store: Store):
        self.store = store

    async def photo_checks_for_site(self, site_id: str):
        return list(self.store.reports.get(site_id, []))


class FakeServices:
    def __init__(self, store: Store):
        self.team = FakeTeam(store)
        self.sites = FakeSites(store)
        self.tasks = FakeTasks(store)
        self.expenses = FakeExpenses(store)
        self.satellite = FakeSatellite(store)
        self.waste = FakeWaste(store)
        self.reports = FakeReports(store)


def sample_store() -> Store:
    """Two lakes, a manager, a coordinator with one task of their own, and waste checks with a private report."""
    store = Store()
    store.add(member("Nusrat Jahan", "manager"))
    coordinator = store.add(member("Karim Uddin", "coordinator"))
    other = store.add(member("Sadia Islam", "coordinator"))
    store.add(member("Admin Person", "admin"))
    gulshan = site("gulshan", "Gulshan Lake", name_bn="গুলশান লেক")
    hatirjheel = site("hatirjheel", "Hatirjheel", status="no_change", open_reports=0, planned_budget=300_000)
    store.sites = [gulshan, hatirjheel]
    store.tasks = [
        task("T-1", gulshan, coordinator),
        task("T-2", gulshan, other, priority="Low", overdue=False, due_date=None),
        task("T-3", hatirjheel, other, status="completed", overdue=False, completed_at=NOW, actual_cost=19_000),
    ]
    store.comparisons["gulshan"] = [
        ComparisonOut(
            id="C-1",
            site_id="gulshan",
            earlier_obs_id=uuid4(),
            later_obs_id=uuid4(),
            delta_m2=-25_000,
            percent=-6.25,
            uncertainty_m2=4_000,
            verdict="decrease",
            reliable=True,
            season_gap_days=12,
            warnings=[],
            saved_by="Nusrat Jahan",
            saved_at=NOW,
            earlier=observation("gulshan", datetime(2025, 1, 10, tzinfo=UTC), 400_000),
            later=observation("gulshan", datetime(2026, 1, 12, tzinfo=UTC), 375_000),
        )
    ]
    store.findings["gulshan"] = [
        WasteDetectionOut(
            id=uuid4(),
            site_id="gulshan",
            observation_id=uuid4(),
            waste_class=kind,
            geometry={"type": "Point", "coordinates": [90.41, 23.79]},
            area_m2=900.0,
            pixel_count=9,
            mean_prob=0.81234,
            max_prob=0.9,
            model_version="segformer-b0",
            status="confirmed" if kind == "debris" else "new",
            reviewed_by="Nusrat Jahan",
            review_note="Seen on the visit",
            created_at=NOW,
        )
        for kind in ("debris", "oil")
    ]
    report = StaffReportOut.model_construct(
        id="R-1",
        site_id="gulshan",
        site_name="Gulshan Lake",
        category="waste_dumping",
        description=REPORT_TEXT,
        observed_at=date(2026, 11, 28),
        status="verified",
        stage="verified",
        resolved=False,
        latitude=23.7901,
        longitude=90.4102,
        reporter={"name": REPORTER_NAME, "contact": REPORTER_PHONE, "email": REPORTER_EMAIL},
        submitted_via="web",
        entered_by=None,
        has_photo_evidence=True,
    )
    unscanned = StaffReportOut.model_construct(id="R-2", site_id="gulshan", observed_at=date(2026, 11, 29))
    store.reports["gulshan"] = [
        (
            report,
            {
                "hasWaste": True,
                "severity": "high",
                "confidence": 0.912345,
                "types": ["Plastic"],
                "summary": "Waste detected in 1 of 1 photo, mainly plastic.",
                "recommendation": "Send a clean-up crew.",
            },
        ),
        (unscanned, None),
    ]
    return store


@dataclass
class Harness:
    app: object
    store: Store
    http: httpx2.AsyncClient

    def by_role(self, role: str) -> Member:
        return next(m for m in self.store.members.values() if m.app_role == role)

    def key(self, role: str = "manager") -> str:
        return self.store.key_for(self.by_role(role))

    async def post(self, body: dict, key: str | None = None, **headers) -> httpx2.Response:
        if key:
            headers["Authorization"] = f"Bearer {key}"
        headers.setdefault("Accept", "application/json, text/event-stream")
        return await self.http.post("/mcp", json=body, headers=headers)

    @asynccontextmanager
    async def session(self, key: str):
        http = httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=self.app),
            base_url="http://test",
            headers={"Authorization": f"Bearer {key}"},
        )
        async with http, streamable_http_client("http://test/mcp", http_client=http) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session


@asynccontextmanager
async def running(monkeypatch, store: Store | None = None, *, database_up: bool = True):
    """A fresh app with fakes in place of the database, its MCP session manager running."""
    from app.main import create_app
    from app.mcp import server as mcp_server
    from app.services import access_keys

    store = store or sample_store()
    monkeypatch.setattr(access_keys, "AccessKeysRepository", lambda db: FakeKeysRepository(store))
    monkeypatch.setattr(access_keys, "TeamRepository", lambda db: FakeTeam(store))
    monkeypatch.setattr(mcp_server, "Services", lambda pool, storage=None: FakeServices(store))
    settings = Settings(_env_file=None, supabase_jwt_secret=SECRET, cors_origins=ORIGIN)
    app = create_app(settings, pool=object() if database_up else None)  # the fakes never touch the pool
    # The session manager's task group must be entered and left in one task, and pytest-asyncio may set a fixture up
    # and tear it down in different ones; so it runs in a task of its own, as the app's lifespan would run it.
    started, stop = asyncio.Event(), asyncio.Event()

    async def serve():
        async with app.state.mcp.session_manager.run():
            started.set()
            await stop.wait()

    server = asyncio.create_task(serve())
    await started.wait()
    try:
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://test") as http:
            yield Harness(app=app, store=store, http=http)
    finally:
        stop.set()
        await server
