"""The moves the flow allows, in one place (BACKEND_PLAN.md §2a).

Every command endpoint asks this module before it changes anything, so a move the flow doesn't allow is refused with
409 and a plain message whoever sends it. CHECK constraints on the status columns back it up. Pure functions: no
database, no clock, so each rule is tested on its own."""

from datetime import date

from app.core.errors import Conflict, Invalid
from app.core.money import taka


def _words(status: str) -> str:
    return status.replace("_", " ")


# --- reasons and short texts ----------------------------------------------------------------------------------------

MIN_REASON = 5
MIN_SUMMARY = 10


def need_text(value: str | None, minimum: int, message: str, *, code: str = "invalid") -> str:
    """The trimmed text, or a 422 with the dialog's own message when it is too short."""
    text = (value or "").strip()
    if len(text) < minimum:
        raise Invalid(message, code=code)
    return text


def need_reason(value: str | None, what: str) -> str:
    """Rejecting, blocking or cancelling must say why, in at least five characters."""
    return need_text(value, MIN_REASON, f"Say why {what} (at least {MIN_REASON} characters).", code="reason_needed")


def not_in_future(day: date, today: date, what: str) -> date:
    if day > today:
        raise Invalid(f"The {what} can't be in the future.", code="date_in_future")
    return day


# --- community reports ----------------------------------------------------------------------------------------------

REPORT_MOVES: set[tuple[str, str]] = {
    ("pending", "under_review"),
    ("pending", "verified"),
    ("under_review", "verified"),
    ("pending", "rejected"),
    ("under_review", "rejected"),
    ("rejected", "under_review"),  # reopen the review
}


def check_report_move(current: str, target: str, *, has_photo_evidence: bool, field_check_done: bool) -> None:
    """Refuses a move the review flow doesn't have. A report with no photo can only be verified after a completed
    field check, since there is nothing else to base the decision on."""
    if (current, target) not in REPORT_MOVES:
        raise Conflict(
            f"A {current.replace('_', ' ')} report can't be moved to {target.replace('_', ' ')}.", code="bad_move"
        )
    if target == "verified" and not has_photo_evidence and not field_check_done:
        raise Conflict(
            "This report has no photo. Send someone to check the place first, then verify it once that task is done.",
            code="field_check_needed",
        )


# --- field tasks ----------------------------------------------------------------------------------------------------

ASSIGNEE = "assignee"
MANAGER = "manager"

# (from, to) -> who may make the move. Only the assignee starts or submits work; only the manager reviews it.
TASK_MOVES: dict[tuple[str, str], str] = {
    ("open", "in_progress"): ASSIGNEE,
    ("blocked", "in_progress"): ASSIGNEE,
    ("in_progress", "blocked"): ASSIGNEE,
    ("in_progress", "awaiting_verification"): ASSIGNEE,
    ("awaiting_verification", "in_progress"): MANAGER,  # sent back with a reason
    ("awaiting_verification", "completed"): MANAGER,
    ("open", "cancelled"): MANAGER,
    ("in_progress", "cancelled"): MANAGER,
    ("blocked", "cancelled"): MANAGER,
    ("cancelled", "open"): MANAGER,  # reopen
}

TASK_CLOSED = ("completed", "cancelled")
TASK_OPEN = ("open", "in_progress", "blocked", "awaiting_verification")
OUTCOMES = ("resolved", "partial", "not_resolved")


def task_move_actor(current: str, target: str) -> str:
    """Who may make this move, or 409 when the flow has no such move."""
    actor = TASK_MOVES.get((current, target))
    if actor is None:
        raise Conflict(
            f"A task that is {current.replace('_', ' ')} can't be moved to {target.replace('_', ' ')}.", code="bad_move"
        )
    return actor


def no_new_spending(task_status: str) -> None:
    if task_status in TASK_CLOSED:
        raise Conflict(f"This task is {task_status}, so no more expenses can be added to it.", code="task_closed")


# --- expenses -------------------------------------------------------------------------------------------------------


def expense_verdict(
    *, is_manager: bool, amount: float, remaining: float, topup_amount: float | None, topup_reason: str | None
) -> str:
    """'approved' (counted at once) or 'pending' (a top-up request the manager decides).

    A manager's own expense is approved. A coordinator's is approved while it fits the task's remaining budget; over it,
    they must ask for at least the shortfall, with a reason."""
    if is_manager or amount <= remaining:
        return "approved"
    shortfall = round(amount - remaining, 2)
    if not topup_amount or topup_amount + 1e-9 < shortfall:
        raise Invalid(
            f"This is {taka(shortfall)} over the task budget. Ask for at least {taka(shortfall)} more.",
            code="topup_too_small",
        )
    need_text(topup_reason, MIN_REASON, "Say why the extra money is needed.", code="reason_needed")
    return "pending"
