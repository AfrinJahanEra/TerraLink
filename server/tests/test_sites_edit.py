"""Editing a lake, withdrawing a decision, and refusing an outline that is not in Bangladesh. No database."""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.errors import Conflict, Invalid, NotFound
from app.repositories.sites import SitesRepository
from app.schemas.sites import DecisionRevokeIn, SiteUpdateIn
from app.services import geo
from app.services.sites import SitesService

DHAKA_POND = [[23.80, 90.40], [23.80, 90.41], [23.81, 90.41], [23.81, 90.40]]


@pytest.mark.parametrize(
    "outline",
    [
        [[51.50, -0.12], [51.50, -0.10], [51.52, -0.10]],  # London
        [[90.40, 23.80], [90.41, 23.80], [90.41, 23.81]],  # latitude and longitude swapped
        [[0.0, 0.0], [0.0, 0.1], [0.1, 0.1]],  # the map's default when nothing was chosen
    ],
)
def test_an_outline_outside_bangladesh_is_refused_with_a_hint(outline):
    with pytest.raises(Invalid) as refused:
        geo.outline_polygon(outline)
    assert refused.value.code == "outline_outside_bangladesh" and "latitude comes first" in refused.value.message


def test_an_island_outside_bangladesh_is_refused_too_and_a_dhaka_pond_is_fine():
    assert geo.outline_polygon(DHAKA_POND).is_valid
    with pytest.raises(Invalid) as refused:
        geo.outline_polygon(DHAKA_POND, [[[51.5, -0.1], [51.5, -0.09], [51.51, -0.09]]])
    assert refused.value.code == "outline_outside_bangladesh"


class FakeConnection:
    @asynccontextmanager
    async def transaction(self):
        yield


class FakePool:
    @asynccontextmanager
    async def acquire(self):
        yield FakeConnection()


@pytest.fixture
def world(monkeypatch):
    state = {"basics": {"id": "zz-pond", "is_custom": True}, "updated": [], "taken": False, "revoked": {"id": 1}}

    async def lock_basics(self, site_id):
        return state["basics"]

    async def name_taken(self, name, *, except_id=None):
        return state["taken"]

    async def update(self, site_id, changes):
        state["updated"].append(changes)

    async def revoke(self, site_id, by, reason):
        state["revoke_args"] = (site_id, by, reason)
        return state["revoked"]

    async def get(self, site_id):
        return SimpleNamespace(id=site_id)

    monkeypatch.setattr(SitesRepository, "lock_basics", lock_basics)
    monkeypatch.setattr(SitesRepository, "name_taken", name_taken)
    monkeypatch.setattr(SitesRepository, "update", update)
    monkeypatch.setattr(SitesRepository, "revoke_latest_decision", revoke)
    monkeypatch.setattr(SitesService, "get", lambda self, site_id: get(self, site_id))
    state["service"] = SitesService(FakePool())
    return state


def manager():
    return SimpleNamespace(id=uuid4(), app_role="manager", name="Nusrat")


async def test_a_lake_the_manager_added_can_be_corrected(world):
    await world["service"].update(
        manager(), "zz-pond", SiteUpdateIn(name="  Mirpur Pond  ", location="Mirpur, Dhaka", review_note="  ")
    )
    assert world["updated"] == [{"name": "Mirpur Pond", "location": "Mirpur, Dhaka", "review_note": None}]


async def test_a_reference_lake_is_fixed_a_taken_name_is_refused_and_an_empty_edit_is_too(world):
    world["basics"] = {"id": "dhanmondi-lake", "is_custom": False}
    with pytest.raises(Conflict) as fixed:
        await world["service"].update(manager(), "dhanmondi-lake", SiteUpdateIn(name="Other"))
    assert fixed.value.code == "site_fixed"

    world["basics"] = {"id": "zz-pond", "is_custom": True}
    world["taken"] = True
    with pytest.raises(Conflict) as taken:
        await world["service"].update(manager(), "zz-pond", SiteUpdateIn(name="Gulshan Lake"))
    assert taken.value.code == "name_taken"
    with pytest.raises(Invalid) as empty:
        await world["service"].update(manager(), "zz-pond", SiteUpdateIn())
    assert empty.value.code == "nothing_to_change"

    world["basics"] = None
    with pytest.raises(NotFound):
        await world["service"].update(manager(), "zz-missing", SiteUpdateIn(location="Mirpur"))
    assert world["updated"] == []


async def test_withdrawing_a_decision_needs_a_reason_and_a_decision_to_withdraw(world):
    boss = manager()
    await world["service"].revoke_decision(boss, "zz-pond", DecisionRevokeIn(reason="  Clicked the wrong lake  "))
    assert world["revoke_args"] == ("zz-pond", boss.id, "Clicked the wrong lake")

    with pytest.raises(Invalid) as no_reason:
        await world["service"].revoke_decision(boss, "zz-pond", DecisionRevokeIn(reason=" "))
    assert no_reason.value.code == "reason_needed"

    world["revoked"] = None
    with pytest.raises(Conflict) as nothing:
        await world["service"].revoke_decision(boss, "zz-pond", DecisionRevokeIn(reason="Wrong lake"))
    assert nothing.value.code == "no_decision"
