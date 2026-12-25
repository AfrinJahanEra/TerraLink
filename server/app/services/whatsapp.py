"""A resident's WhatsApp update about their report, sent by n8n after the manager has read it (n8n/README.md).

The manager still drafts and edits the message in TerraLink (services/reporter_message.py); pressing Send queues one job.
The job holds the report id and the approved text, never the phone number: the worker reads the number from the report
when it sends, so it is not copied into the queue. Without the n8n webhook set up, nothing here is used and the manager
opens WhatsApp on their own phone, as before."""

import re

from app.core.errors import Conflict, Invalid, NotFound
from app.integrations.n8n import N8nWhatsApp, WhatsAppFailed, WhatsAppRejected
from app.repositories.jobs import Job, JobsRepository
from app.repositories.notifications import NotificationsRepository

JOB = "send_whatsapp"
KIND = "reporter_update"
MAX_LENGTH = 1000
_MOBILE = re.compile(r"^(?:880|0)?(1[3-9]\d{8})$")


def whatsapp_number(contact: str | None) -> str | None:
    """A Bangladeshi mobile number as WhatsApp wants it (8801XXXXXXXXX), or None. Same rule as whatsappNumber() in
    app/src/features/community/utils/whatsapp.js."""
    match = _MOBILE.match(re.sub(r"\D", "", contact or ""))
    return f"880{match.group(1)}" if match else None


def masked(number: str) -> str:
    """How the history shows the number: enough to recognise it, not enough to copy it."""
    return f"WhatsApp +{number[:5]}••••{number[-3:]}"


async def queue_update(pool, sender: N8nWhatsApp, report_id: str, message: str) -> dict:
    if not sender.configured:
        raise Conflict(
            "Sending through n8n is not set up on this server. Open WhatsApp instead.", code="whatsapp_not_configured"
        )
    text = (message or "").strip()
    if not text or len(text) > MAX_LENGTH:
        raise Invalid(f"Write a message of 1 to {MAX_LENGTH} characters.", code="invalid_message")
    async with pool.acquire() as connection, connection.transaction():
        exists = await connection.fetchval("select exists (select 1 from community_reports where id = $1)", report_id)
        if not exists:
            raise NotFound("No such report.")
        if whatsapp_number(await NotificationsRepository(connection).reporter_contact(report_id)) is None:
            raise Invalid("This report has no Bangladeshi mobile number to send to.", code="no_whatsapp_number")
        job_id = await JobsRepository(connection).enqueue(JOB, {"report_id": report_id, "message": text})
    return {"queued": True, "job_id": job_id}


async def deliver(pool, sender: N8nWhatsApp, job: Job) -> dict:
    """The worker's side: read the number now, hand the message to n8n, and record the result in the history."""
    report_id, text = job.payload["report_id"], job.payload["message"]
    repo = NotificationsRepository(pool)
    number = whatsapp_number(await repo.reporter_contact(report_id))
    if number is None:
        return {"skipped": "the report no longer has a mobile number"}
    record = {
        "channel": "whatsapp",
        "kind": KIND,
        "subject": text[:120],
        "recipient_name": None,
        "recipient_email": masked(number),
        "report_id": report_id,
    }
    if not sender.configured:
        await repo.log(status="failed", reason="Sending through n8n is not set up.", **record)
        return {"failed": "not set up"}
    try:
        answer = await sender.send(to=number, text=text, report_id=report_id)
    except WhatsAppRejected as error:
        await repo.log(status="failed", reason=str(error)[:500], **record)
        return {"failed": str(error)[:500]}
    except WhatsAppFailed as error:
        if job.attempts >= job.max_attempts:
            await repo.log(status="failed", reason=str(error)[:500], **record)
        raise
    await repo.log(status="sent", **record)
    return {"sent": True, "n8n": answer if isinstance(answer, dict) else {}}
