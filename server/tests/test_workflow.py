from datetime import date

import pytest

from app.core.clock import today_in_dhaka
from app.core.errors import Conflict, Invalid
from app.services import workflow as w


def test_today_is_the_dhaka_date_not_utc():
    from datetime import UTC, datetime

    late_in_utc = datetime(2026, 10, 8, 19, 30, tzinfo=UTC)  # already the 9th in Dhaka (UTC+6)
    assert today_in_dhaka(late_in_utc) == date(2026, 10, 9)


@pytest.mark.parametrize("text", [None, "", "   ", "abc", " ab  "])
def test_a_reason_needs_five_characters(text):
    with pytest.raises(Invalid) as caught:
        w.need_reason(text, "the report is rejected")
    assert caught.value.code == "reason_needed" and "at least 5" in caught.value.message


def test_a_good_reason_is_trimmed():
    assert w.need_reason("  Not at this lake ", "x") == "Not at this lake"


def test_dates_cannot_be_in_the_future():
    today = date(2026, 10, 9)
    assert w.not_in_future(today, today, "date") == today
    with pytest.raises(Invalid) as caught:
        w.not_in_future(date(2026, 10, 10), today, "date you saw it")
    assert caught.value.code == "date_in_future"


ALL_REPORT = ["pending", "under_review", "verified", "rejected"]


@pytest.mark.parametrize("current", ALL_REPORT)
@pytest.mark.parametrize("target", ALL_REPORT)
def test_report_moves_are_exactly_the_flow(current, target):
    allowed = (current, target) in {
        ("pending", "under_review"), ("pending", "verified"), ("under_review", "verified"),
        ("pending", "rejected"), ("under_review", "rejected"), ("rejected", "under_review"),
    }  # fmt: skip
    if allowed:
        w.check_report_move(current, target, has_photo_evidence=True, field_check_done=False)
    else:
        with pytest.raises(Conflict) as caught:
            w.check_report_move(current, target, has_photo_evidence=True, field_check_done=False)
        assert caught.value.code == "bad_move"


def test_a_report_without_a_photo_needs_a_finished_field_check_to_be_verified():
    with pytest.raises(Conflict) as caught:
        w.check_report_move("under_review", "verified", has_photo_evidence=False, field_check_done=False)
    assert caught.value.code == "field_check_needed"
    w.check_report_move("under_review", "verified", has_photo_evidence=False, field_check_done=True)
    w.check_report_move("under_review", "rejected", has_photo_evidence=False, field_check_done=False)


TASK = ["open", "in_progress", "blocked", "awaiting_verification", "completed", "cancelled"]


def test_every_task_move_names_who_makes_it():
    assert w.task_move_actor("open", "in_progress") == w.ASSIGNEE
    assert w.task_move_actor("in_progress", "awaiting_verification") == w.ASSIGNEE
    assert w.task_move_actor("awaiting_verification", "in_progress") == w.MANAGER
    assert w.task_move_actor("awaiting_verification", "completed") == w.MANAGER
    assert w.task_move_actor("blocked", "cancelled") == w.MANAGER
    assert w.task_move_actor("cancelled", "open") == w.MANAGER


@pytest.mark.parametrize("target", TASK)
def test_a_completed_task_goes_nowhere(target):
    with pytest.raises(Conflict):
        w.task_move_actor("completed", target)


def test_work_cannot_skip_the_proof_step():
    for current, target in [("open", "completed"), ("in_progress", "completed"), ("open", "awaiting_verification"),
                            ("blocked", "awaiting_verification"), ("open", "blocked")]:  # fmt: skip
        with pytest.raises(Conflict):
            w.task_move_actor(current, target)


def test_no_spending_on_a_closed_task():
    for status in ("completed", "cancelled"):
        with pytest.raises(Conflict) as caught:
            w.no_new_spending(status)
        assert caught.value.code == "task_closed"
    w.no_new_spending("in_progress")


def test_a_manager_expense_is_always_approved():
    assert (
        w.expense_verdict(is_manager=True, amount=9000, remaining=100, topup_amount=None, topup_reason=None)
        == "approved"
    )


def test_a_coordinator_expense_within_the_remaining_budget_is_approved_at_once():
    assert (
        w.expense_verdict(is_manager=False, amount=500, remaining=500, topup_amount=None, topup_reason=None)
        == "approved"
    )


def test_over_the_budget_needs_a_top_up_of_at_least_the_shortfall_and_a_reason():
    ask = dict(is_manager=False, amount=1500, remaining=1000)
    with pytest.raises(Invalid) as caught:
        w.expense_verdict(**ask, topup_amount=None, topup_reason=None)
    assert caught.value.code == "topup_too_small"
    with pytest.raises(Invalid):
        w.expense_verdict(**ask, topup_amount=499, topup_reason="Boat was dearer")
    with pytest.raises(Invalid) as caught:
        w.expense_verdict(**ask, topup_amount=500, topup_reason="  ")
    assert caught.value.code == "reason_needed"
    assert w.expense_verdict(**ask, topup_amount=500, topup_reason="Boat was dearer") == "pending"
