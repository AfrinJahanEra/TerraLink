"""Drafts the WhatsApp message a manager sends to the resident who reported a problem.

Gemini writes a short Bangla + English message about that lake and how far the report has got. It receives the report's
facts only (lake, type of problem, stage, task outcomes, date seen, how many residents reported it): never anyone's name,
phone, email or description, which can contain personal details. A draft that leaves out the report id, the lake or the link, or that
runs too long, is replaced by the fixed template, as is any failure or a server without a Gemini key.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

import asyncpg

from app.core.errors import NotFound
from app.integrations.gemini import MessageWriter
from app.repositories.reports import ReportsRepository
from app.schemas.reports import ReporterMessageOut, StaffReportOut

log = logging.getLogger("terralink.reporter_message")

AI_TIMEOUT_SECONDS = 15.0
MAX_LENGTH = 900

CATEGORY = {
    "waste_dumping": "waste dumping",
    "water_pollution": "water pollution",
    "encroachment": "possible encroachment",
    "water_level": "a water-level concern",
    "other": "a problem",
}
OUTCOME = {"resolved": "resolved", "partial": "partly resolved", "not_resolved": "not resolved"}

# What each stage means for the resident, in both languages, for the template.
STAGE_TEXT = {
    "submitted": ("আমরা আপনার রিপোর্টটি পেয়েছি এবং শীঘ্রই দেখব।", "We have received it and will look at it soon."),
    "under_review": ("আমাদের দল রিপোর্টটি যাচাই করছে।", "Our team is checking it now."),
    "verified": ("রিপোর্টটি যাচাই করা হয়েছে, শীঘ্রই কাজ শুরু হবে।", "It has been verified and work will start soon."),
    "action_taken": ("আমাদের মাঠকর্মীরা কাজ শুরু করেছেন।", "Our field team is working on it."),
    "resolved": ("সমস্যাটি সমাধান হয়েছে।", "The problem has been fixed."),
    "rejected": ("আমরা সমস্যাটি নিশ্চিত করতে পারিনি।", "We could not confirm the problem from this report."),
}

SYSTEM_PROMPT = """You write one short WhatsApp message from TerraLink, a lake and wetland monitoring service in Bangladesh,
to a resident who reported a problem at a lake. Write it in Bangla first, then the same message in English.
Rules:
- At most 45 words in each language. Warm, plain and respectful. No greeting by name.
- Mention the report id and the lake name exactly as given.
- Say where the report is now using only the facts given. Never invent dates, people, numbers or promises.
- If more than one resident reported it, you may say how many, using the number given.
- If the problem is fixed, thank them for helping their lake.
- End with the tracking link exactly as given, on its own line.
- Plain text only: no markdown, no emojis, no hashtags."""


@dataclass(frozen=True)
class MessageFacts:
    report_id: str
    lake: str
    problem: str
    stage: str
    outcomes: tuple[str, ...]
    observed: str
    link: str
    # The reporter and everyone who added a photo or whose report was merged in: a number, never who they are.
    residents: int = 1


def facts_of(report: StaffReportOut, app_url: str) -> MessageFacts:
    """The report facts a message may use. Nothing here identifies the reporter."""
    outcomes = tuple(
        OUTCOME.get(str(task.resolution.get("outcome")), "")
        for task in report.tasks
        if task.resolution and task.resolution.get("outcome")
    )
    return MessageFacts(
        report_id=report.id,
        lake=report.site_name or "the reported place",
        problem=CATEGORY.get(report.category, "a problem"),
        stage=report.stage,
        outcomes=tuple(outcome for outcome in outcomes if outcome),
        observed=report.observed_at.isoformat(),
        link=f"{app_url.rstrip('/')}/explore?report={report.id}",
        residents=1 + len(report.followers),
    )


def template_message(facts: MessageFacts) -> str:
    bangla, english = STAGE_TEXT.get(facts.stage, STAGE_TEXT["under_review"])
    if facts.residents > 1:
        bangla += f" {facts.residents} জন বাসিন্দা সমস্যাটি জানিয়েছেন।"
        english += f" {facts.residents} residents reported this problem."
    return (
        f"আপনার রিপোর্ট {facts.report_id} ({facts.lake}): {bangla} ধন্যবাদ!\n"
        f"Your report {facts.report_id} ({facts.lake}): {english} Thank you!\n"
        f"{facts.link}"
    )


def build_prompt(facts: MessageFacts) -> str:
    outcomes = ", ".join(facts.outcomes) or "none yet"
    return (
        f"Report id: {facts.report_id}\n"
        f"Lake: {facts.lake}\n"
        f"Problem reported: {facts.problem}, seen on {facts.observed}\n"
        f"Stage now: {facts.stage.replace('_', ' ')}\n"
        f"Cleanup task outcomes: {outcomes}\n"
        f"Residents who reported this problem: {facts.residents}\n"
        f"Tracking link: {facts.link}"
    )


def acceptable(draft: str, facts: MessageFacts) -> bool:
    """A draft is used only if it names the report and the lake, carries the link and is short enough."""
    return (
        bool(draft)
        and len(draft) <= MAX_LENGTH
        and facts.report_id in draft
        and facts.lake in draft
        and facts.link in draft
    )


class ReporterMessageService:
    def __init__(self, pool: asyncpg.Pool, writer: MessageWriter | None, app_url: str):
        self.pool = pool
        self.writer = writer
        self.app_url = app_url

    async def draft(self, report_id: str) -> ReporterMessageOut:
        report = await ReportsRepository(self.pool).staff_get(report_id)
        if report is None:
            raise NotFound("No such report.")
        return await self.draft_for(report)

    async def draft_for(self, report: StaffReportOut) -> ReporterMessageOut:
        facts = facts_of(report, self.app_url)
        if self.writer is not None:
            try:
                draft = await asyncio.wait_for(
                    asyncio.to_thread(self.writer.write, system=SYSTEM_PROMPT, prompt=build_prompt(facts)),
                    timeout=AI_TIMEOUT_SECONDS,
                )
                if acceptable(draft, facts):
                    return ReporterMessageOut(message=draft, source="ai")
                log.info("Gemini draft for %s failed the checks; using the template", report.id)
            except Exception as exc:  # any AI failure falls back to the template
                log.warning("Gemini reporter message failed (%s): %s", type(exc).__name__, exc)
        return ReporterMessageOut(message=template_message(facts), source="template")
