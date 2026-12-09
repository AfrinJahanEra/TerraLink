from uuid import uuid4

import pytest

from app.core.errors import Forbidden
from app.schemas.team import Member
from app.services.auth import DEACTIVATED, NOT_ON_THE_TEAM, SIGN_IN_OFF, require_team_member


def member(**overrides) -> Member:
    values = dict(
        id=uuid4(),
        auth_user_id=uuid4(),
        name="Nusrat Jahan",
        initials="NJ",
        email="nusrat@example.org",
        job_title="Project Manager",
        app_role="manager",
        can_sign_in=True,
        deactivated=False,
        availability="available",
        capacity=None,
    )
    values.update(overrides)
    return Member(**values)


def test_an_active_member_with_sign_in_on_is_let_through():
    ok = member()
    assert require_team_member(ok) is ok


def test_someone_not_on_the_team_is_told_to_ask_the_admin():
    with pytest.raises(Forbidden) as caught:
        require_team_member(None)
    assert caught.value.message == NOT_ON_THE_TEAM and caught.value.code == "not_on_team"


def test_a_member_whose_sign_in_is_off_is_refused():
    with pytest.raises(Forbidden) as caught:
        require_team_member(member(can_sign_in=False))
    assert caught.value.message == SIGN_IN_OFF and caught.value.code == "sign_in_off"


def test_a_member_without_a_role_is_refused_even_if_sign_in_is_on():
    with pytest.raises(Forbidden) as caught:
        require_team_member(member(app_role=None))
    assert caught.value.code == "sign_in_off"


def test_a_deactivated_member_is_refused_and_told_so():
    with pytest.raises(Forbidden) as caught:
        require_team_member(member(deactivated=True))
    assert caught.value.message == DEACTIVATED and caught.value.code == "deactivated"


def test_deactivated_wins_over_everything_else():
    with pytest.raises(Forbidden) as caught:
        require_team_member(member(deactivated=True, can_sign_in=False, app_role=None))
    assert caught.value.code == "deactivated"
