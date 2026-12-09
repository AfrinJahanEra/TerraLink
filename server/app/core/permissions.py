"""Who can do what. The Python twin of app/src/domain/access.js.

This is the single permission table: routes ask `can(role, "tasks.create")` (or depend on `require_permission`) and
nothing else decides. tests/test_permissions.py loads access.js through Node and fails if the two tables drift apart,
apart from the additions listed in ADDITIONS_OVER_THE_FRONTEND.

"Own" permissions (marked below) also require the task to be assigned to the person. That second check needs the task,
so the service layer makes it; this table only says whether the role may try.
"""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    COORDINATOR = "coordinator"


ADMIN, MANAGER, COORDINATOR = Role.ADMIN, Role.MANAGER, Role.COORDINATOR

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
        "team.view": [ADMIN, MANAGER],
        "reports.view": [MANAGER],
        "assistant.use": [MANAGER, COORDINATOR],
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
        "team.manage": [ADMIN, MANAGER],  # add members and edit their details (BACKEND_PLAN.md §1a)
        "reports.share": [MANAGER],
        "workspace.reset": [MANAGER],
        # New in the backend (the frontend adopts them when it is switched over)
        "accounts.manage": [ADMIN],  # turn sign-in on or off, set the role, passwords, deactivate (§1a)
        "community.enter": [MANAGER],  # enter a report for a resident without a smartphone (§2a)
        "satellite_waste.review": [MANAGER],  # confirm or dismiss satellite findings (§4c)
    }.items()
}

# What differs from access.js: permissions it does not have yet, and two it grants to the admin as well.
# The parity test allows exactly these differences.
ADDITIONS_OVER_THE_FRONTEND = {"accounts.manage", "community.enter", "satellite_waste.review"}
ADMIN_ADDED_TO = {"team.view", "team.manage"}


def can(role: str | None, permission: str) -> bool:
    """False for an unknown permission or role, so a typo never grants access."""
    return role is not None and role in PERMISSIONS.get(permission, frozenset())


def permissions_for(role: str | None) -> list[str]:
    """The permissions a role has, sorted. GET /me returns this so the frontend's can() agrees with the server."""
    return sorted(permission for permission in PERMISSIONS if can(role, permission))
