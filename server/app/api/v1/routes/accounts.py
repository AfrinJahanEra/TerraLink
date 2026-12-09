from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import get_pool, require_permission
from app.schemas.accounts import AccountOut, CreateAccountIn, PasswordIn, PatchAccountIn
from app.schemas.team import Member
from app.services.accounts import AccountsService

router = APIRouter(prefix="/admin/accounts", tags=["accounts"])

Admin = Annotated[Member, Depends(require_permission("accounts.manage"))]


def service(request: Request) -> AccountsService:
    return AccountsService(get_pool(request), request.app.state.auth_admin)


Accounts = Annotated[AccountsService, Depends(service)]


@router.get("", response_model=list[AccountOut])
async def list_accounts(_: Admin, accounts: Accounts):
    """Everyone on the team and whether they can sign in."""
    return await accounts.list()


@router.post("", response_model=AccountOut, status_code=201)
async def create_account(admin: Admin, accounts: Accounts, body: CreateAccountIn):
    """Give someone a sign-in, with a temporary password or an invite link. There is no public sign-up."""
    return await accounts.create(admin, body)


@router.patch("/{member_id}", response_model=AccountOut)
async def change_account(member_id: UUID, admin: Admin, accounts: Accounts, body: PatchAccountIn):
    """Change a role, turn sign-in on or off, or deactivate. 409 if it strands open tasks or removes the last admin."""
    return await accounts.update(admin, member_id, body)


@router.post("/{member_id}/password", status_code=204)
async def set_password(member_id: UUID, admin: Admin, accounts: Accounts, body: PasswordIn):
    await accounts.set_password(admin, member_id, body.password)
    return Response(status_code=204)


@router.post("/{member_id}/invite", status_code=204)
async def resend_invite(member_id: UUID, admin: Admin, accounts: Accounts):
    """Email the person a link to choose a new password."""
    await accounts.resend_invite(admin, member_id)
    return Response(status_code=204)
