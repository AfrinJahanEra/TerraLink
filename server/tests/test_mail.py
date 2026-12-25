"""The email building blocks: layout, templates, iCalendar and the MIME message. No database or mail server needed."""

import socket
from datetime import date, time

import pytest

from app.integrations.email import Email, EmailFailed, EmailRejected, SmtpMailer, build_message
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
        expense_id="EXP-3", approved=False, amount=900, topup=500, granted=None, description="Gloves", task_id="TL-1", site_name="L",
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


def test_invitations_are_written_by_our_calendar_package_and_names_cannot_break_a_line():
    """The .ics text comes from ics-calendar-mcp (our reusable MCP server's package), which can read it back too."""
    from ics_calendar_mcp.ics import parse_ics

    event = Event(uid="tl-9-deadline", title="TL-9 due: Fence", day=date(2026, 12, 20), reminder_minutes=1440)
    ics = invite_ics(
        event,
        organizer=("", "mail@terralink.test"),
        attendees=[('Rahim "R"\r\nUddin', "rahim@t.test"), ("No email", "")],
        url="https://app.test/tasks?task=TL-9",
    )
    assert "PRODID:-//ics-calendar-mcp//EN" in ics.split("\r\n")
    [read] = parse_ics(ics)
    assert read.uid == "tl-9-deadline@terralink.app" and read.all_day and read.start == date(2026, 12, 20)
    assert read.organizer.name == "TerraLink" and read.organizer.email == "mail@terralink.test"
    assert [(p.name, p.email) for p in read.attendees] == [("Rahim R Uddin", "rahim@t.test")]


def test_ics_text_escapes_backslash_newline_comma_and_semicolon():
    from app.mail.calendar import escape_text

    assert escape_text("a\\b\nc,d;e") == r"a\\b\nc\,d\;e"


async def test_an_email_really_goes_over_smtp_with_login_and_a_refused_address_is_final():
    """Against a local SMTP server: the message arrives with its calendar part; a refused address is not retried."""
    controller_module = pytest.importorskip("aiosmtpd.controller")
    from aiosmtpd.smtp import AuthResult

    received, logins = [], []

    class Handler:
        async def handle_RCPT(self, server, session, envelope, address, rcpt_options):
            if address.startswith("gone"):
                return "550 5.1.1 no such user"
            envelope.rcpt_tos.append(address)
            return "250 OK"

        async def handle_DATA(self, server, session, envelope):
            received.append((envelope.rcpt_tos, envelope.content.decode()))
            return "250 OK"

    def accept(server, session, envelope, mechanism, data):
        logins.append((data.login, data.password))
        return AuthResult(success=True)

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = controller_module.Controller(
        Handler(), hostname="127.0.0.1", port=port, authenticator=accept, auth_require_tls=False
    )
    server.start()
    try:
        mailer = SmtpMailer(
            host="127.0.0.1", port=port, user="mail@terralink.test", password="ab cd ef", require_tls=False
        )
        message_id = await mailer.send(
            Email(
                "rahim@t.test",
                "Rahim Uddin",
                "New task: ঢাকা",
                "plain",
                "<p>html</p>",
                ics="BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n",
            )
        )
        with pytest.raises(EmailRejected) as refused:
            await mailer.send(Email("gone@t.test", None, "s", "t", "<p>h</p>"))
        assert str(refused.value) == "The mail server refused this address (550 5.1.1 no such user)."
    finally:
        server.stop()
    assert logins[0] == (b"mail@terralink.test", b"abcdef")  # the spaces in an app password are not part of it
    [(to, raw)] = received
    assert to == ["rahim@t.test"] and message_id in raw
    assert "text/calendar" in raw and 'method="REQUEST"' in raw


async def test_an_unreachable_mail_server_is_worth_another_try():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]  # nothing is listening on it
    mailer = SmtpMailer(host="127.0.0.1", port=port, user="a@b.co", password="x", require_tls=False, timeout=3)
    with pytest.raises(EmailFailed):
        await mailer.send(Email("rahim@t.test", None, "s", "t", "<p>h</p>"))


def test_an_invitation_without_a_video_link_says_so_and_has_no_join_button():
    common = dict(
        title="Field sync", day=date(2026, 12, 20), start=time(10, 0), minutes=30, agenda="Gate keys", recipient_name="Rahim",
        organizer_name="Nusrat", calendar_url="", task_id="", task_title="", site_name="Dhanmondi Lake",
        site_location="Dhaka", task_url="",
    )  # fmt: skip
    with_link = t.meeting_invite(**common, meet_url="https://meet.google.com/abc-defg")
    without = t.meeting_invite(**common, meet_url="")
    assert "Join with Google Meet" in with_link.html and "meet.google.com/abc-defg" in with_link.text
    assert "Join with Google Meet" not in without.html and "no video link" in without.text
    assert (
        "Gate keys" in without.text and "Dhanmondi Lake" in without.text
    )  # the time, place and agenda are all still there
