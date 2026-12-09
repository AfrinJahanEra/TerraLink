"""The rules that protect access, tested on their own with a fake team (no database)."""

from uuid import uuid4

import pytest

from app.core.errors import Conflict
from app.schemas.accounts import PatchAccountIn
from app.schemas.team import Member
from app.services.accounts import AccountsService


def member(role="admin", **overrides) -> Member:
    values = dict(
        id=uuid4(), auth_user_id=uuid4(), name="Some One", initials="SO", email="s@x.org", job_title="Office Operator",
        app_role=role, can_sign_in=True, deactivated=False, availability="available", capacity=None,
    )  # fmt: skip
    values.update(overrides)
    return Member(**values)


class FakeTeam:
    def __init__(self, other_admins=1, open_tasks=()):
        self.other_admins, self.tasks = other_admins, list(open_tasks)

    async def other_active_admins(self, member_id):
        return self.other_admins

    async def open_tasks(self, member_id):
        return self.tasks


async def check(team, by, target, **patch):
    await AccountsService(None, None)._check_change(team, by, target, PatchAccountIn(**patch))


@pytest.mark.parametrize("patch", [{"can_sign_in": False}, {"deactivated": True}, {"role": "manager"}])
async def test_the_only_admin_who_can_sign_in_cannot_be_removed_or_demoted(patch):
    with pytest.raises(Conflict) as caught:
        await check(FakeTeam(other_admins=0), member("manager"), member("admin"), **patch)
    assert caught.value.code == "last_admin"


async def test_an_admin_can_be_demoted_when_another_admin_remains():
    await check(FakeTeam(other_admins=1), member("manager"), member("admin"), role="manager")


async def test_an_admin_who_cannot_sign_in_anyway_does_not_count_as_the_last_one():
    await check(FakeTeam(other_admins=0), member("manager"), member("admin", can_sign_in=False), deactivated=True)


async def test_open_tasks_block_a_coordinator_and_are_listed():
    tasks = [{"id": "TL-001", "title": "Clear", "status": "open"}]
    with pytest.raises(Conflict) as caught:
        await check(FakeTeam(open_tasks=tasks), member("admin"), member("coordinator"), can_sign_in=False)
    assert caught.value.code == "has_open_tasks" and caught.value.details == {"open_tasks": tasks}


async def test_open_tasks_do_not_matter_for_a_manager():
    await check(FakeTeam(open_tasks=[{"id": "TL-001"}]), member("admin"), member("manager"), can_sign_in=False)


async def test_nobody_changes_their_own_access():
    me = member("admin")
    for patch in ({"can_sign_in": False}, {"deactivated": True}, {"role": "manager"}):
        with pytest.raises(Conflict) as caught:
            await check(FakeTeam(), me, me, **patch)
        assert caught.value.code == "own_account"


async def test_turning_sign_in_on_needs_a_login_and_a_role_and_no_deactivation():
    for target, code in (
        (member("manager", auth_user_id=None, can_sign_in=False), "no_login"),
        (member(None, can_sign_in=False), "role_needed"),
        (member("manager", can_sign_in=False, deactivated=True), "deactivated"),
    ):
        with pytest.raises(Conflict) as caught:
            await check(FakeTeam(), member("admin"), target, can_sign_in=True)
        assert caught.value.code == code
