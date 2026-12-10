"""Sending email over SMTP (the Python side of server/node/src/email/emailService.js).

Everything that needs to send mail takes a `Mailer`, so tests hand in a fake and the worker hands in `SmtpMailer`.
An email is plain data (`Email`); `build_message` turns it into the MIME message, with the calendar invitation as a
`text/calendar; method=REQUEST` part, which Gmail, Outlook and Apple Mail show as an invitation with Accept buttons."""

import re
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Protocol

import aiosmtplib

ADDRESS = re.compile(r"^[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]+$")


class EmailNotConfigured(Exception):
    """SMTP_USER or SMTP_PASS is missing. Retrying cannot fix this, so the worker logs it and moves on."""


class EmailRejected(Exception):
    """The mail server refused this message or this address for good (a retry would be refused again)."""


class EmailFailed(Exception):
    """A failure that may pass: the server was unreachable, slow or busy. The worker tries again later."""


@dataclass(frozen=True)
class Attachment:
    filename: str
    data: bytes
    mime: str = "application/pdf"


@dataclass(frozen=True)
class Email:
    to_email: str
    to_name: str | None
    subject: str
    text: str
    html: str
    ics: str = ""  # an iCalendar REQUEST, shown by mail apps as an invitation
    attachments: tuple[Attachment, ...] = ()


class Mailer(Protocol):
    @property
    def configured(self) -> bool: ...

    async def send(self, email: Email) -> str:
        """Sends it and returns the message id. Raises EmailNotConfigured, EmailRejected or EmailFailed."""
        ...


def build_message(email: Email, *, from_name: str, from_address: str, reply_to: str = "") -> EmailMessage:
    if not ADDRESS.match(email.to_email or ""):
        raise EmailRejected("The recipient does not have a valid email address.")
    message = EmailMessage()
    message["From"] = formataddr((from_name, from_address))
    message["To"] = formataddr((email.to_name, email.to_email)) if email.to_name else email.to_email
    if reply_to:
        message["Reply-To"] = reply_to
    message["Subject"] = " ".join(email.subject.split())  # one line: a newline in a header is how mail gets injected
    message["Message-ID"] = make_msgid(domain=from_address.split("@")[-1])
    message.set_content(email.text)
    message.add_alternative(email.html, subtype="html")
    if email.ics:
        message.add_alternative(email.ics, subtype="calendar", params={"method": "REQUEST"})
    for item in email.attachments:
        maintype, _, subtype = item.mime.partition("/")
        message.add_attachment(item.data, maintype=maintype, subtype=subtype, filename=item.filename)
    return message


def refusal(error: Exception) -> str:
    """What the manager reads in the history, in plain words, keeping the mail server's own code and reason."""
    if isinstance(error, aiosmtplib.SMTPAuthenticationError):
        return "The mail server did not accept the sign-in. Check SMTP_USER and SMTP_PASS (for Gmail, an app password)."
    if isinstance(error, aiosmtplib.SMTPRecipientsRefused) and error.recipients:
        error = error.recipients[0]
    reason = " ".join(str(part) for part in (getattr(error, "code", ""), getattr(error, "message", "")) if part)
    what = "the sender address" if isinstance(error, aiosmtplib.SMTPSenderRefused) else "this address"
    return f"The mail server refused {what} ({reason or error})."


class SmtpMailer:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        user: str,
        password: str,
        from_name: str = "TerraLink",
        reply_to: str = "",
        timeout: float = 20,
        require_tls: bool = True,  # False only for the test's local mail server, which has no certificate
    ):
        self.host, self.port, self.user = host, port, user.strip()
        # Gmail shows app passwords in groups of four; the spaces are not part of the password.
        self.password = re.sub(r"\s+", "", password)
        self.from_name, self.reply_to, self.timeout = from_name, reply_to.strip(), timeout
        self.require_tls = require_tls

    @classmethod
    def from_settings(cls, settings) -> "SmtpMailer":
        return cls(
            host=settings.smtp_host,
            port=settings.smtp_port,
            user=settings.smtp_user,
            password=settings.smtp_pass,
            from_name=settings.smtp_from_name,
            reply_to=settings.smtp_reply_to,
        )

    @property
    def configured(self) -> bool:
        return bool(self.user and self.password)

    @property
    def missing(self) -> list[str]:
        return [name for name, value in (("SMTP_USER", self.user), ("SMTP_PASS", self.password)) if not value]

    async def send(self, email: Email) -> str:
        if not self.configured:
            raise EmailNotConfigured(f"Email is not set up. Add {' and '.join(self.missing)} to server/.env.")
        message = build_message(email, from_name=self.from_name, from_address=self.user, reply_to=self.reply_to)
        try:
            await aiosmtplib.send(
                message,
                hostname=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                use_tls=self.port == 465,  # port 465 is TLS from the first byte; 587 and others upgrade with STARTTLS
                start_tls=None if self.port == 465 or not self.require_tls else True,
                timeout=self.timeout,
            )
        except (
            aiosmtplib.SMTPRecipientRefused,
            aiosmtplib.SMTPRecipientsRefused,
            aiosmtplib.SMTPSenderRefused,
            aiosmtplib.SMTPAuthenticationError,
        ) as error:
            raise EmailRejected(refusal(error)) from error
        except (aiosmtplib.SMTPException, OSError, TimeoutError) as error:
            raise EmailFailed(
                "The mail server could not be reached or was busy. It was tried more than once."
            ) from error
        return message["Message-ID"]
