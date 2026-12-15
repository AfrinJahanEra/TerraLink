import json
import shutil
import subprocess

import pytest

from app.core.permissions import (
    PERMISSIONS,
    Role,
    can,
    permissions_for,
)
from tests.conftest import REPO

ACCESS_JS = REPO / "app" / "src" / "domain" / "access.js"


def frontend_table():
    """The PERMISSIONS object of access.js, read by Node itself so nothing is re-typed here."""
    script = f"import('{ACCESS_JS.as_uri()}').then(m => console.log(JSON.stringify(m.PERMISSIONS)))"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30).stdout
    return json.loads(out)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")


@needs_node
def test_every_permission_has_the_same_roles_here_and_in_the_frontend():
    js = frontend_table()
    assert set(js) == set(PERMISSIONS), f"only in one of them: {set(js) ^ set(PERMISSIONS)}"
    for permission, roles in js.items():
        assert {role.value for role in PERMISSIONS[permission]} == set(roles), permission


def test_admin_runs_accounts_and_nothing_of_the_programme():
    # The assistant is on the list for questions about team members and about the public documents; the admin also
    # keeps the document library.
    assert permissions_for("admin") == [
        "accounts.manage",
        "assistant.use",
        "atlas.view",
        "certificates.issue",
        "docs.manage",
        "documents.manage",
        "team.manage",
        "team.view",
        "volunteer.review",
        "volunteer.view",
    ]


def test_only_the_admin_manages_accounts():
    assert can("admin", "accounts.manage")
    assert not can("manager", "accounts.manage") and not can("coordinator", "accounts.manage")


def test_the_manager_and_the_admin_can_both_add_team_members():
    assert can("manager", "team.manage") and can("admin", "team.manage")
    assert not can("coordinator", "team.manage") and not can("coordinator", "team.view")


def test_a_coordinator_cannot_reach_money_or_other_peoples_records():
    for permission in (
        "budget.view",
        "budget.edit",
        "expenses.approve",
        "sites.view",
        "community.view",
        "tasks.create",
    ):
        assert not can("coordinator", permission), permission


def test_only_the_coordinator_progresses_tasks_and_the_manager_reviews_them():
    assert can("coordinator", "tasks.progress") and not can("manager", "tasks.progress")
    assert can("manager", "tasks.review") and not can("coordinator", "tasks.review")


def test_unknown_roles_and_permissions_grant_nothing():
    assert not can(None, "tasks.view")
    assert not can("visitor", "tasks.view")
    assert not can("manager", "tasks.fly")
    assert permissions_for(None) == []


def test_roles_are_the_four_sign_in_roles():
    assert {role.value for role in Role} == {"admin", "manager", "coordinator", "volunteer"}
    assert all(isinstance(roles, frozenset) and roles for roles in PERMISSIONS.values())


def test_a_volunteer_reaches_only_their_own_things_and_the_atlas():
    assert permissions_for("volunteer") == ["atlas.view", "volunteer.profile"]
    for permission in ("tasks.view", "budget.view", "sites.view", "team.view", "community.view", "assistant.use"):
        assert not can("volunteer", permission), permission


def test_volunteers_are_reviewed_by_the_admin_and_assigned_by_the_manager():
    assert can("admin", "volunteer.review") and not can("manager", "volunteer.review")
    assert can("manager", "volunteer.assign") and not can("admin", "volunteer.assign")
    assert (
        can("admin", "volunteer.view") and can("manager", "volunteer.view") and not can("coordinator", "volunteer.view")
    )
    assert can("admin", "certificates.issue") and not can("manager", "certificates.issue")
    assert not can("coordinator", "volunteer.profile") and not can("manager", "volunteer.profile")
