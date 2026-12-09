"""Who is allowed through (BACKEND_PLAN.md §1a). A valid Supabase sign-in proves who someone is; it never proves they
may use TerraLink. That is decided by the person's row on the team."""

from app.core.errors import Forbidden
from app.schemas.team import Member

NOT_ON_THE_TEAM = "Your email is not on the TerraLink team. Ask your admin."
SIGN_IN_OFF = "Your account can't sign in yet. Ask your admin to turn it on."
DEACTIVATED = "This account has been deactivated. Ask your admin if that is a mistake."


def require_team_member(member: Member | None) -> Member:
    """Returns the member if they may use the API, else raises Forbidden saying why in plain words."""
    if member is None:
        raise Forbidden(NOT_ON_THE_TEAM, code="not_on_team")
    if member.deactivated:
        raise Forbidden(DEACTIVATED, code="deactivated")
    if not member.can_sign_in or member.app_role is None:
        raise Forbidden(SIGN_IN_OFF, code="sign_in_off")
    return member
