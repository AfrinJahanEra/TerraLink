"""Today, in Dhaka. Date-only fields (observed_at, due_date, expense date) are Dhaka calendar dates, and "not in the
future", "due today" and "overdue" all mean the Dhaka date, as todayInDhaka() does in the app (BACKEND_PLAN.md §2a)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

DHAKA = ZoneInfo("Asia/Dhaka")


def today_in_dhaka(now: datetime | None = None) -> date:
    return (now or datetime.now(DHAKA)).astimezone(DHAKA).date()
