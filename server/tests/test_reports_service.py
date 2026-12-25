"""Rules of the reports service that need no database: what counts as evidence, and when a task may be created."""

from contextlib import asynccontextmanager
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.errors import Invalid
from app.repositories.media import MediaRepository
from app.repositories.reports import ReportsRepository
from app.schemas.reports import ReviewIn
from app.schemas.tasks import TaskDraft
from app.services.reports import ReportsService


def report(report_id: str, *, status="verified", resolved=False, site_id="dhanmondi-lake"):
    return SimpleNamespace(id=report_id, site_id=site_id, status=status, resolved=resolved)


async def test_only_open_unrejected_reports_count_as_evidence_for_a_lake(monkeypatch):
    rows = [
        report("R-1", status="pending"),
        report("R-2", status="verified"),
        report("R-3", status="rejected"),  # a rejected report proves nothing
        report("R-4", status="verified", resolved=True),  # a cleaned-up problem is not current evidence
        report("R-5", status="verified", site_id="ramna-lake"),  # another lake
    ]

    async def staff_list(self):
        return rows

    asked = []

    async def analyses_for(self, ids):
        asked.extend(ids)
        return {}

    monkeypatch.setattr(ReportsRepository, "staff_list", staff_list)
    monkeypatch.setattr(MediaRepository, "analyses_for", analyses_for)

    checks = await ReportsService(object()).photo_checks_for_site("dhanmondi-lake")
    assert [item.id for item, _ in checks] == ["R-1", "R-2"]
    assert asked == ["R-1", "R-2"]  # the scans of the left-out reports are not even read


class FakeConnection:
    @asynccontextmanager
    async def transaction(self):
        yield


class FakePool:
    @asynccontextmanager
    async def acquire(self):
        yield FakeConnection()


@pytest.mark.parametrize("status", ["rejected", "under_review"])
async def test_a_task_can_only_be_created_while_verifying(monkeypatch, status):
    async def lock(self, report_id):
        return {"status": "pending", "has_photo_evidence": True}

    async def field_check_done(self, report_id):
        return True

    monkeypatch.setattr(ReportsRepository, "lock", lock)
    monkeypatch.setattr(ReportsRepository, "field_check_done", field_check_done)
    draft = TaskDraft(title="Clear it", assignee_id=uuid4(), due_date=date(2030, 1, 1))
    manager = SimpleNamespace(app_role="manager", id=uuid4(), name="Manager")

    with pytest.raises(Invalid) as refused:
        await ReportsService(FakePool(), today=date(2026, 2, 1)).review(
            manager, "R-1", ReviewIn(status=status, note="reason given", task=draft)
        )
    assert refused.value.code == "task_needs_verified"
