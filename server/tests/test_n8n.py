"""The n8n pieces that need no database (n8n/README.md): the WhatsApp webhook client, the number rule, the new emails."""

import json
from datetime import date, time
from pathlib import Path

import httpx
import pytest

from app.integrations.n8n import N8nWhatsApp, WhatsAppFailed, WhatsAppRejected
from app.mail import templates as t
from app.services.whatsapp import _MOBILE, masked, whatsapp_number

HOOK = "https://n8n.test/webhook/terralink-whatsapp"
SECRET = "n8n-webhook-secret-for-tests-0123456789"


@pytest.mark.parametrize(
    ("contact", "number"),
    [
        ("01712345678", "8801712345678"),
        ("+880 1712-345678", "8801712345678"),
        ("8801912345678", "8801912345678"),
        ("01212345678", None),  # not a mobile prefix
        ("0171234567", None),  # one digit short
        ("karim@t.test", None),
        (None, None),
    ],
)
def test_the_number_rule_matches_the_apps(contact, number):
    assert whatsapp_number(contact) == number


def test_the_server_and_the_app_use_one_number_rule():
    """The app builds the Open WhatsApp link with whatsappNumber(), the server sends with whatsapp_number(): if one rule
    changes, so must the other, or the button and the Send would disagree about who can be reached."""
    app_rule = (Path(__file__).parents[2] / "app/src/features/community/utils/whatsapp.js").read_text(encoding="utf-8")
    assert "replace(/\\D/g, '')" in app_rule and f"match(/{_MOBILE.pattern}/)" in app_rule


def test_the_history_shows_only_part_of_the_number():
    assert masked("8801712345678") == "WhatsApp +88017••••678"


def test_it_is_only_set_up_with_an_address_and_a_long_secret():
    assert N8nWhatsApp(HOOK, SECRET).configured
    assert not N8nWhatsApp("", SECRET).configured
    assert not N8nWhatsApp(HOOK, "short").configured
    assert not N8nWhatsApp("ftp://n8n.test/hook", SECRET).configured


async def test_the_webhook_gets_the_number_text_and_secret():
    seen = []

    def n8n(request: httpx.Request) -> httpx.Response:
        seen.append((str(request.url), request.headers["X-TerraLink-Secret"], json.loads(request.content)))
        return httpx.Response(200, json={"sent": True})

    sender = N8nWhatsApp(HOOK, SECRET, transport=httpx.MockTransport(n8n))
    assert await sender.send(to="8801712345678", text="Fixed.", report_id="RPT-001") == {"sent": True}
    assert seen == [(HOOK, SECRET, {"to": "8801712345678", "text": "Fixed.", "report_id": "RPT-001"})]


@pytest.mark.parametrize(
    ("status", "error"),
    [(400, WhatsAppRejected), (401, WhatsAppRejected), (429, WhatsAppFailed), (502, WhatsAppFailed)],
)
async def test_a_refusal_is_final_and_a_busy_n8n_is_worth_another_try(status, error):
    sender = N8nWhatsApp(HOOK, SECRET, transport=httpx.MockTransport(lambda request: httpx.Response(status)))
    with pytest.raises(error):
        await sender.send(to="8801712345678", text="x", report_id="RPT-001")


async def test_n8n_out_of_reach_is_worth_another_try():
    def down(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(WhatsAppFailed):
        await N8nWhatsApp(HOOK, SECRET, transport=httpx.MockTransport(down)).send(
            to="8801712345678", text="x", report_id="R"
        )


def test_the_meeting_reminder_says_today_and_the_time_in_dhaka():
    mail = t.meeting_reminder(
        title="Field sync", day=date(2026, 12, 20), start=time(10, 30), minutes=45, agenda="North bank",
        recipient_name="Rahim Uddin", organizer_name="Nusrat Jahan", meet_url="https://meet.google.com/abc-defg-hij",
        task_id="TL-7", task_title="Clear the bank", site_name="Hatirjheel Lake", site_location="Dhaka", task_url="",
    )  # fmt: skip
    assert mail.subject == "Today at 10:30 am: Field sync"
    assert "10:30 am – 11:15 am (GMT+6, Dhaka)" in mail.text and "https://meet.google.com/abc-defg-hij" in mail.text
    assert mail.ics == ""  # the invitation already put it in the calendar


def test_the_weekly_summary_lists_the_numbers_and_the_late_tasks():
    late = [
        {
            "id": f"TL-{n}",
            "title": "Fence",
            "site_name": "Gulshan Lake",
            "due_date": date(2026, 12, n),
            "assignee": "Rahim",
        }
        for n in range(1, 6)
    ]
    mail = t.weekly_digest(
        manager_name="Nusrat Jahan", as_of=date(2026, 12, 20), overdue=7, overdue_tasks=late, to_verify=2, completed=4,
        open_reports=3, new_reports=1, pending_expenses=2, pending_amount=4500, over_budget=["Gulshan Lake"],
        tasks_url="https://app.test/tasks", budget_url="https://app.test/budget",
    )  # fmt: skip
    assert mail.subject == "Weekly summary · Sunday 20 December 2026"
    assert "TL-1 · Fence · Gulshan Lake · due Tuesday 1 December 2026 · Rahim" in mail.text
    assert "…and 2 more." in mail.text and "2 · ৳4,500" in mail.text and "Gulshan Lake" in mail.text
