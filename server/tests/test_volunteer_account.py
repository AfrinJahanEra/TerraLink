"""A volunteer can erase their account, and an admin can withdraw a certificate. No database: stand-in repositories."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.repositories.team import TeamRepository
from app.repositories.volunteers import VolunteersRepository
from app.schemas.team import Member
from app.schemas.volunteers import CertificateRevokeIn, VerifiedCertificateOut
from app.services.volunteers import VolunteersService


class FakeConnection:
    @asynccontextmanager
    async def transaction(self):
        yield


class FakePool:
    @asynccontextmanager
    async def acquire(self):
        yield FakeConnection()


class FakeAuth:
    def __init__(self, fail_delete=False):
        self.deleted, self.banned, self.fail_delete = [], [], fail_delete

    async def delete_user(self, user_id):
        if self.fail_delete:
            raise RuntimeError("Auth is down")
        self.deleted.append(user_id)

    async def set_banned(self, user_id, banned):
        self.banned.append((user_id, banned))


def volunteer(**changes) -> Member:
    values = dict(
        id=uuid4(), auth_user_id=uuid4(), name="Sadia Akter", initials="SA", email="sadia@example.org",
        job_title="Volunteer", app_role="volunteer", can_sign_in=True, deactivated=False, availability="available",
        capacity=None,
    )  # fmt: skip
    return Member(**values | changes)


@pytest.fixture
def world(monkeypatch):
    state = {"erased": [], "events": [], "current": None}

    async def by_id(self, member_id, *, lock=False):
        return state["current"]

    async def add_event(self, member_id, action, by, detail=None):
        state["events"].append((action, detail))

    async def erase(self, member_id):
        state["erased"].append(member_id)

    monkeypatch.setattr(TeamRepository, "by_id", by_id)
    monkeypatch.setattr(TeamRepository, "add_event", add_event)
    monkeypatch.setattr(VolunteersRepository, "erase_volunteer", erase)
    return state


async def test_erasing_removes_the_records_first_and_then_the_sign_in(world):
    me = volunteer()
    world["current"], auth = me, FakeAuth()
    await VolunteersService(FakePool(), auth).erase_account(me)
    assert world["erased"] == [me.id] and world["events"] == [("account_erased", None)]
    assert auth.deleted == [me.auth_user_id] and auth.banned == []


async def test_if_deleting_the_sign_in_fails_it_is_banned_and_the_records_stay_erased(world):
    me = volunteer()
    world["current"], auth = me, FakeAuth(fail_delete=True)
    await VolunteersService(FakePool(), auth).erase_account(me)
    assert world["erased"] == [me.id]
    assert auth.banned == [(me.auth_user_id, True)]


async def test_only_a_volunteer_can_do_it_and_only_once(world):
    manager = volunteer(app_role="manager", job_title="Project Manager")
    with pytest.raises(Forbidden):
        await VolunteersService(FakePool(), FakeAuth()).erase_account(manager)
    gone = volunteer(deactivated=True)
    world["current"] = gone
    with pytest.raises(NotFound):
        await VolunteersService(FakePool(), FakeAuth()).erase_account(gone)
    assert world["erased"] == []


@pytest.fixture
def certificates(monkeypatch):
    state = {"row": {"id": 5, "volunteer_id": uuid4(), "status": "issued"}, "revoked": [], "events": []}

    async def certificate(self, certificate_id, *, lock=False):
        return state["row"]

    async def revoke(self, certificate_id, by, reason):
        state["revoked"].append((certificate_id, reason))
        state["row"] = state["row"] | {"status": "revoked"}
        return True

    async def add_event(self, member_id, action, by, detail=None):
        state["events"].append(action)

    monkeypatch.setattr(VolunteersRepository, "certificate", certificate)
    monkeypatch.setattr(VolunteersRepository, "revoke_certificate", revoke)
    monkeypatch.setattr(TeamRepository, "add_event", add_event)
    return state


def admin():
    return SimpleNamespace(id=uuid4())


async def test_an_admin_can_withdraw_an_issued_certificate_once(certificates, monkeypatch):
    # CertificateOut needs full rows; the service's answer is not what this test is about.
    from app.schemas import volunteers as schemas

    monkeypatch.setattr(schemas, "CertificateOut", lambda **row: row)
    monkeypatch.setattr("app.services.volunteers.CertificateOut", lambda **row: row)
    service = VolunteersService(FakePool(), FakeAuth())
    answer = await service.revoke(admin(), 5, CertificateRevokeIn(reason="  Issued to the wrong person  "))
    assert certificates["revoked"] == [(5, "Issued to the wrong person")] and certificates["events"] == [
        "certificate_revoked"
    ]
    assert answer["status"] == "revoked"
    with pytest.raises(Conflict) as again:
        await service.revoke(admin(), 5, CertificateRevokeIn(reason="Once more"))
    assert again.value.code == "not_issued"


async def test_a_missing_certificate_and_a_blank_reason_are_refused(certificates):
    service = VolunteersService(FakePool(), FakeAuth())
    certificates["row"] = None
    with pytest.raises(NotFound):
        await service.revoke(admin(), 5, CertificateRevokeIn(reason="No such one"))
    with pytest.raises(Invalid):
        await service.revoke(admin(), 5, CertificateRevokeIn(reason="   "))


def test_the_public_check_says_when_a_certificate_was_revoked():
    row = dict(code="ABC123", volunteer_name="Former volunteer", title="Certificate", kind="contribution",
               tasks_count=1, issued_at=datetime(2026, 2, 1, tzinfo=UTC))  # fmt: skip
    assert VerifiedCertificateOut(**row).status == "issued"
    revoked = VerifiedCertificateOut(**row, status="revoked", revoked_at=datetime(2026, 3, 1, tzinfo=UTC))
    assert revoked.status == "revoked" and revoked.revoked_at.month == 3
