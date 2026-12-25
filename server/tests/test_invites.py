"""An invited person who has not opened the invitation cannot be given work; getting in for the first time clears that."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api.deps import current_member
from app.core.errors import Invalid
from app.repositories.team import TeamRepository
from app.schemas.team import Member
from app.services.tasks import TasksService


def person(**overrides) -> Member:
    values = dict(
        id=uuid4(), auth_user_id=uuid4(), name="Rahim Uddin", initials="RU", email="rahim@example.org",
        job_title="Field Coordinator", app_role="coordinator", can_sign_in=True, deactivated=False,
        availability="available", capacity=4,
    )  # fmt: skip
    values.update(overrides)
    return Member(**values)


async def test_work_cannot_be_given_to_someone_who_has_not_opened_their_invitation(monkeypatch):
    invited = person(invite_pending=True)

    async def by_id(self, member_id, *, lock=False):
        return invited

    monkeypatch.setattr(TeamRepository, "by_id", by_id)
    with pytest.raises(Invalid) as refused:
        await TasksService(object())._require_eligible(object(), invited.id)
    assert refused.value.code == "invite_pending" and "Rahim Uddin" in refused.value.message

    invited_then_in = invited.model_copy(update={"invite_pending": False})

    async def by_id_again(self, member_id, *, lock=False):
        return invited_then_in

    monkeypatch.setattr(TeamRepository, "by_id", by_id_again)
    assert await TasksService(object())._require_eligible(object(), invited.id) == invited_then_in


async def test_getting_in_for_the_first_time_is_how_an_invitation_counts_as_opened(monkeypatch):
    invited = person(invite_pending=True)
    events, accepted = [], []

    async def by_auth_user_id(self, auth_user_id):
        return invited

    async def accept_invite(self, member_id):
        first = not accepted
        accepted.append(member_id)
        return first

    async def add_event(self, member_id, action, by, detail=None):
        events.append((action, member_id))

    monkeypatch.setattr(TeamRepository, "by_auth_user_id", by_auth_user_id)
    monkeypatch.setattr(TeamRepository, "accept_invite", accept_invite)
    monkeypatch.setattr(TeamRepository, "add_event", add_event)

    verifier = SimpleNamespace(verify=lambda token: _identity(invited))
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(verifier=verifier, pool=object())))
    member = await current_member(request, "any-token")
    assert member.invite_pending is False
    assert events == [("invite_accepted", invited.id)]


async def _identity(member):
    return SimpleNamespace(user_id=member.auth_user_id, email=member.email)
