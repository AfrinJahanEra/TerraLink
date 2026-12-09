"""The email building blocks: layout, templates, iCalendar and the MIME message. No database or mail server needed."""

from datetime import date, time

import pytest

from app.integrations.email import Email, EmailRejected, build_message
from app.mail import templates as t
from app.mail.calendar import Event, invite_ics
from app.mail.layout import render_email


def test_text_in_an_email_is_escaped_and_only_web_links_become_buttons():
    html, text = render_email(
        title="<b>Hi</b>", rows=[("Task", "TL-1 & more")], button={"label": "Open", "url": "javascript:alert(1)"}
    )
    assert "<b>Hi</b>" not in html and "&lt;b&gt;Hi&lt;/b&gt;" in html
    assert "TL-1 &amp; more" in html
    assert 'href=""' in html  # a javascript: link is dropped
    assert "Task: TL-1 & more" in text


def test_the_assignment_email_carries_a_deadline_invitation_that_is_valid_ics():
    mail = t.task_assigned(
        task_id="TL-7", title="Clear the bank, north", description="Bags; gloves", priority="High", due=date(2026, 12, 20),
        site_name="Hatirjheel Lake", site_location="Dhaka", budget=4000, assigned_by="Nusrat Jahan",
        assignee_name="Rahim Uddin", assignee_email="rahim@t.test", task_url="https://app.test/tasks?task=TL-7",
        organizer_email="mail@terralink.test",
    )  # fmt: skip
    assert mail.subject == "New task: Clear the bank, north · due Sunday 20 December 2026"
    assert "৳4,000" in mail.text
    lines = mail.ics.split("\r\n")
    assert lines[0] == "BEGIN:VCALENDAR" and "METHOD:REQUEST" in lines
    assert "DTSTART;VALUE=DATE:20261220" in lines and "DTEND;VALUE=DATE:20261221" in lines
    assert "TRIGGER:-P1D" in lines
    assert all(len(line.encode()) <= 75 for line in lines)  # folded as RFC 5545 asks
    assert "SUMMARY:TL-7 due: Clear the bank\\, north" in mail.ics
    off = t.task_assigned(
        task_id="TL-7", title="x", description="", priority="Low", due=date(2026, 12, 20), site_name="L", site_location="",
        budget=0, assigned_by="N", assignee_name="R", assignee_email="r@t.test", task_url="https://a.test", with_calendar=False,
    )  # fmt: skip
    assert off.ics == "" and "calendar" not in off.text.lower()


def test_a_timed_meeting_is_in_dhaka_time_and_ends_after_its_length():
    event = Event(uid="m", title="Sync", day=date(2026, 12, 20), start=time(10, 30), minutes=45)
    ics = invite_ics(event, organizer=("TerraLink", "a@b.co"), attendees=[("R", "r@t.test")])
    assert "DTSTART:20261220T043000Z" in ics and "DTEND:20261220T051500Z" in ics  # 10:30 in GMT+6 is 04:30 UTC
    assert t.time_range(date(2026, 12, 20), time(10, 30), 45) == "10:30 am – 11:15 am (GMT+6, Dhaka)"


def test_the_money_and_overspend_emails_say_the_amounts():
    mail = t.over_budget(
        site_name="Ramna Lake", planned=10000, actual=12500.5, manager_name="N", budget_url="https://a.test/budget"
    )
    assert "৳10,000" in mail.text and "৳12,500.50" in mail.text and "৳2,500.50" in mail.text
    no = t.expense_decided(
        expense_id="EXP-3", approved=False, amount=900, topup=500, description="Gloves", task_id="TL-1", site_name="L",
        note="Use the existing stock", requester_name="R", reviewer_name="N", link_url="https://a.test",
    )  # fmt: skip
    assert no.subject == "Money request not approved: EXP-3" and "Use the existing stock" in no.text


def test_the_message_has_text_html_and_calendar_parts_and_one_line_headers():
    email = Email(
        "rahim@t.test",
        "Rahim Uddin",
        "Hello\r\nBcc: evil@x.test",
        "plain",
        "<p>html</p>",
        ics="BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n",
    )
    message = build_message(email, from_name="TerraLink", from_address="mail@terralink.test")
    assert message["Subject"] == "Hello Bcc: evil@x.test" and message["Bcc"] is None
    assert [p.get_content_type() for p in message.iter_parts()] == ["text/plain", "text/html", "text/calendar"]
    assert message.get_payload()[2].get_param("method") == "REQUEST"


def test_a_bad_address_is_refused_before_anything_is_sent():
    with pytest.raises(EmailRejected):
        build_message(Email("not-an-address", None, "s", "t", "h"), from_name="T", from_address="a@b.co")


def test_ics_text_escapes_backslash_newline_comma_and_semicolon():
    from app.mail.calendar import escape_text

    assert escape_text("a\\b\nc,d;e") == r"a\\b\nc\,d\;e"
