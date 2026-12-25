"""Residents hear what happened to their report: verified, rejected, or fixed. No database or mail server."""

from types import SimpleNamespace

import pytest

from app.mail import templates as t
from app.repositories.jobs import JobsRepository
from app.repositories.notifications import NotificationsRepository
from app.services import delivery, notify
from app.services.reports import contact_and_email

SETTINGS = SimpleNamespace(app_url="https://app.test", smtp_user="mail@terralink.test")


@pytest.mark.parametrize(
    ("contact", "email", "expected"),
    [
        ("01712345678", None, ("01712345678", None)),  # a phone number stays a phone number
        ("Rahim@Example.org", None, ("Rahim@Example.org", "rahim@example.org")),  # one box: an email typed there counts
        ("01712345678", " Rahim@Example.org ", ("01712345678", "rahim@example.org")),  # both given: both kept
        ("  ", "", (None, None)),
        (None, None, (None, None)),
        ("not an email@", None, ("not an email@", None)),
    ],
)
def test_an_email_typed_in_the_phone_or_email_box_can_be_written_to(contact, email, expected):
    assert contact_and_email(contact, email) == expected


@pytest.mark.parametrize(
    ("outcome", "subject", "phrase"),
    [
        ("verified", "Your report was checked: R-7", "confirmed it"),
        ("rejected", "Your report was reviewed: R-7", "could not act on it"),
        ("resolved", "Your report led to a fix: R-7", "was dealt with"),
    ],
)
def test_each_outcome_says_what_happened_in_plain_words(outcome, subject, phrase):
    mail = t.report_update(
        name="Rahim", report_id="R-7", outcome=outcome, category="waste_dumping", site_name="Dhanmondi Lake",
        note="Photo too dark <b>sorry</b>", url="https://app.test/explore",
    )  # fmt: skip
    assert mail.subject == subject and phrase in mail.text and "Dhanmondi Lake" in mail.text
    assert "<b>sorry</b>" not in mail.html  # the reviewer's note is typed by a person, so it is escaped


class FakeRepo:
    def __init__(self, **report):
        self.report_row = {"id": "R-7", "category": "waste_dumping", "status": "verified", "resolved": False,
                           "site_name": "Dhanmondi Lake"} | report  # fmt: skip

    async def report(self, report_id):
        return self.report_row


async def write(outcome, **report):
    return await delivery._write(
        FakeRepo(**report), SETTINGS, {"kind": "report_update", "report_id": "R-7", "outcome": outcome, "note": ""},
        "Rahim", "rahim@t.test", None,
    )  # fmt: skip


async def test_an_email_is_only_sent_for_what_is_still_true():
    assert await write("verified", status="verified") is not None
    assert await write("verified", status="rejected") is None  # it was verified, then rejected before this went out
    assert await write("rejected", status="rejected") is not None
    assert await write("rejected", status="under_review") is None  # reopened since
    assert await write("resolved", resolved=True) is not None
    assert await write("resolved", resolved=False) is None  # the fix was not confirmed after all


async def test_the_email_is_recorded_against_the_report_it_is_about():
    _, about = await write("verified")
    assert about == {"report_id": "R-7"}


@pytest.fixture
def queue(monkeypatch):
    queued = []

    async def enqueue(self, job_type, payload=None, *, run_after=None):
        queued.append(payload)

    async def contacts(self, report_id):
        return [("rahim@t.test", "Rahim"), ("sadia@t.test", None)]

    async def waiting(self, kind, **match):
        return match.get("to_email") == "sadia@t.test"  # Sadia already has this one waiting to go

    monkeypatch.setattr(JobsRepository, "enqueue", enqueue)
    monkeypatch.setattr(NotificationsRepository, "report_contacts", contacts)
    monkeypatch.setattr(NotificationsRepository, "queued", waiting)
    return queued


async def test_everyone_on_the_report_is_told_once(queue):
    assert await notify.report_update(object(), "R-7", "resolved", "Cleaned up") == 1
    assert [(q["to_email"], q["outcome"], q["note"]) for q in queue] == [("rahim@t.test", "resolved", "Cleaned up")]
