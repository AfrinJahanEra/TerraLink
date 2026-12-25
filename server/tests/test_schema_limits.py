"""The bounds in app/schemas/limits.py: a value the database or the page could not hold is refused with a 422 up front."""

import json
from datetime import date

import pytest
from pydantic import ValidationError

from app.schemas.expenses import ExpenseIn, TopUpRequest
from app.schemas.limits import MAX_AMOUNT
from app.schemas.meetings import MeetingIn
from app.schemas.reports import ReportIn, ReviewIn
from app.schemas.sites import BudgetIn, SiteCreateIn
from app.schemas.tasks import BudgetIn as TaskBudgetIn
from app.schemas.tasks import PlanIn, SubmissionIn, TaskIn

ASSIGNEE = "11111111-1111-1111-1111-111111111111"
PHOTO = "22222222-2222-2222-2222-222222222222"


def task(**changes) -> dict:
    return {
        "title": "Clear the inlet",
        "site_id": "SITE-1",
        "assignee_id": ASSIGNEE,
        "due_date": "2026-03-01",
    } | changes


def report(**changes) -> dict:
    return {
        "category": "waste_dumping",
        "description": "Plastic along the edge.",
        "location": {"lat": 23.79, "lon": 90.41},
        "observed_at": "2026-02-15",
    } | changes


def expense(**changes) -> dict:
    return {
        "task_id": "T-1",
        "category": "labor",
        "amount": 500,
        "date": "2026-02-15",
        "description": "Day labour",
    } | changes


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), -1, MAX_AMOUNT + 1, 1e12])
def test_money_must_be_finite_non_negative_and_fit_the_column(bad):
    with pytest.raises(ValidationError):
        TaskIn(**task(estimated_cost=bad))
    with pytest.raises(ValidationError):
        PlanIn(estimated_cost=bad)
    with pytest.raises(ValidationError):
        BudgetIn(planned=bad)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 0, -5, MAX_AMOUNT + 1])
def test_a_request_to_add_money_must_be_more_than_nothing_and_finite(bad):
    with pytest.raises(ValidationError):
        ExpenseIn(**expense(amount=bad))
    with pytest.raises(ValidationError):
        TaskBudgetIn(amount=bad)
    with pytest.raises(ValidationError):
        TopUpRequest(amount=bad, reason="more")


def test_the_largest_real_amount_and_a_zero_estimate_are_accepted():
    assert TaskIn(**task(estimated_cost=0)).estimated_cost == 0
    assert TaskIn(**task(estimated_cost=MAX_AMOUNT)).estimated_cost == MAX_AMOUNT
    assert ExpenseIn(**expense(amount=0.5)).amount == 0.5
    assert BudgetIn(planned=0).planned == 0


def test_nan_is_refused_when_it_arrives_as_json_text():
    # Python's json module parses the bare token NaN, so a request body can carry it past a naive `< 0` check.
    body = json.loads(
        '{"title": "x", "site_id": "S", "assignee_id": "'
        + ASSIGNEE
        + '", "due_date": "2026-03-01", "estimated_cost": NaN}'
    )
    with pytest.raises(ValidationError):
        TaskIn(**body)


@pytest.mark.parametrize("bad", ["1950-06-01", "1999-12-31", "2101-01-01", "9999-12-31"])
def test_impossible_years_are_refused_for_sightings_deadlines_and_spending(bad):
    with pytest.raises(ValidationError):
        ReportIn(**report(observed_at=bad))
    with pytest.raises(ValidationError):
        TaskIn(**task(due_date=bad))
    with pytest.raises(ValidationError):
        SubmissionIn(summary="done", completed_on=bad, photo_ids=[PHOTO])
    with pytest.raises(ValidationError):
        ExpenseIn(**expense(date=bad))
    with pytest.raises(ValidationError):
        MeetingIn(title="Sync", date=bad, start_time="10:00", duration_minutes=30)


def test_ordinary_dates_are_accepted():
    assert ReportIn(**report(observed_at="2026-02-15")).observed_at == date(2026, 2, 15)
    assert TaskIn(**task(due_date="2030-01-01")).due_date == date(2030, 1, 1)


def test_text_has_a_ceiling_so_one_request_cannot_fill_every_managers_screen():
    two_megabytes = "x" * 2_000_000
    with pytest.raises(ValidationError):
        ReportIn(**report(description=two_megabytes))
    with pytest.raises(ValidationError):
        ReportIn(**report(reporter_name="n" * 201))
    with pytest.raises(ValidationError):
        ReviewIn(status="rejected", note="x" * 2001)
    with pytest.raises(ValidationError):
        TaskIn(**task(title="t" * 201))
    with pytest.raises(ValidationError):
        ExpenseIn(**expense(description="d" * 501))
    # The web form's own 600-character limit sits well inside the server's.
    assert len(ReportIn(**report(description="y" * 600)).description) == 600


def test_a_drawn_outline_must_be_real_coordinates_and_a_sane_size():
    ring = [[23.0, 90.0], [23.0, 90.1], [23.1, 90.1]]
    assert len(SiteCreateIn(name="Pond", location="Savar", outline=ring).outline) == 3
    with pytest.raises(ValidationError):
        SiteCreateIn(name="Pond", location="Savar", outline=[[23.0, 90.0], [23.0, float("nan")], [23.1, 90.1]])
    with pytest.raises(ValidationError):
        SiteCreateIn(name="Pond", location="Savar", outline=[[23.0], [23.0, 90.1], [23.1, 90.1]])
    with pytest.raises(ValidationError):
        SiteCreateIn(name="Pond", location="Savar", outline=[[23.0, 90.0]] * 5001)
    with pytest.raises(ValidationError):
        SiteCreateIn(name="Pond", location="Savar", outline=ring, planned_budget=float("inf"))
