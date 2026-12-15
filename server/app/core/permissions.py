"""Who can do what. The Python twin of app/src/domain/access.js.

This is the single permission table: routes ask `can(role, "tasks.create")` (or depend on `require_permission`) and
nothing else decides. tests/test_permissions.py loads access.js through Node and fails if the two tables drift apart.

"Own" permissions (marked below) also require the task to be assigned to the person. That second check needs the task,
so the service layer makes it; this table only says whether the role may try.
"""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    COORDINATOR = "coordinator"
    VOLUNTEER = "volunteer"


ADMIN, MANAGER, COORDINATOR, VOLUNTEER = Role.ADMIN, Role.MANAGER, Role.COORDINATOR, Role.VOLUNTEER

PERMISSIONS: dict[str, frozenset[Role]] = {
    permission: frozenset(roles)
    for permission, roles in {
        # Pages
        "sites.view": [MANAGER],
        "sites.review": [MANAGER],
        "map.directions": [COORDINATOR],
        "measurement.run": [MANAGER],
        "community.view": [MANAGER],
        "tasks.view": [MANAGER, COORDINATOR],  # a coordinator sees own tasks only
        "budget.view": [MANAGER],
        "team.view": [ADMIN, MANAGER],  # the admin keeps the team list, never the programme
        "reports.view": [MANAGER],
        "assistant.use": [ADMIN, MANAGER, COORDINATOR],  # the admin asks about members only
        "atlas.view": [ADMIN, MANAGER, COORDINATOR, VOLUNTEER],  # the water atlas; visitors see it without an account
        # Volunteers (docs/VOLUNTEERS.md): a volunteer works only on their own form, sites, assignments, certificates.
        "volunteer.profile": [VOLUNTEER],
        "volunteer.review": [ADMIN],  # approve or reject a volunteer, suspend them
        "volunteer.view": [ADMIN, MANAGER],  # see approved volunteers and where they can work
        "volunteer.assign": [MANAGER],  # put an approved volunteer on a lake they are available or interested at
        "certificates.issue": [ADMIN],
        # The document library the assistant answers from (docs/DOCUMENT_SEARCH.md): public PDFs only.
        # The live /docs page (docs/DOCS_MODULE.md): switch it on or off, schedule it, edit its sections and team.
        "docs.manage": [ADMIN],
        "documents.manage": [ADMIN],  # add, retry and remove documents. Anyone who may ask the assistant may read them.
        # Actions
        "tasks.create": [MANAGER],
        "tasks.assign": [MANAGER],
        "tasks.progress": [COORDINATOR],  # own tasks only; never the manager, who reviews the work
        "tasks.review": [MANAGER],
        "tasks.cancel": [MANAGER],
        "tasks.comment": [MANAGER, COORDINATOR],  # a coordinator on own tasks only
        "tasks.remind": [MANAGER],
        "expenses.add": [MANAGER, COORDINATOR],  # a coordinator on own tasks only
        "expenses.approve": [MANAGER],
        "budget.edit": [MANAGER],
        "sites.decide": [MANAGER],
        "sites.add": [MANAGER],
        "measurement.save": [MANAGER],
        "community.review": [MANAGER],
        "schedule.manage": [MANAGER],
        "team.manage": [ADMIN, MANAGER],  # edit the details of people already on the team (BACKEND_PLAN.md §1a)
        "reports.share": [MANAGER],
        "workspace.reset": [MANAGER],
        "accounts.manage": [ADMIN],  # add and invite people, sign-in on or off, role, passwords, deactivate (§1a)
        "community.enter": [MANAGER],  # enter a report for a resident without a smartphone (§2a)
        "satellite_waste.review": [MANAGER],  # confirm or dismiss satellite findings (§4c)
    }.items()
}

# This table and app/src/domain/access.js are the same list: tests/test_permissions.py fails if either one drifts.


def can(role: str | None, permission: str) -> bool:
    """False for an unknown permission or role, so a typo never grants access."""
    return role is not None and role in PERMISSIONS.get(permission, frozenset())


def permissions_for(role: str | None) -> list[str]:
    """The permissions a role has, sorted. GET /me returns this so the frontend's can() agrees with the server."""
    return sorted(permission for permission in PERMISSIONS if can(role, permission))
