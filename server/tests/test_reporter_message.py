"""The WhatsApp update to a resident: Gemini's draft when it is safe, otherwise the fixed template."""

from datetime import UTC, date, datetime

from app.schemas.reports import Follower, Reporter, StaffReportOut, TaskRef
from app.services.reporter_message import ReporterMessageService, build_prompt, facts_of, template_message

APP_URL = "https://terralink.example"


def report(stage="resolved", outcome="resolved") -> StaffReportOut:
    return StaffReportOut(
        id="RPT-012",
        site_id="dhanmondi-lake",
        site_name="Dhanmondi Lake",
        category="waste_dumping",
        description="Rahim from house 12 keeps dumping here, call 01712345678",
        observed_at=date(2026, 11, 2),
        status="verified",
        stage=stage,
        resolved=stage == "resolved",
        latitude=23.74,
        longitude=90.37,
        reporter=Reporter(name="Ayesha Khan", contact="01712345678", email="ayesha@example.com"),
        submitted_via="web",
        entered_by=None,
        has_photo_evidence=True,
        photo_ids=[],
        tasks=[TaskRef(id="TL-120", title="Clear the north bank", status="completed", resolution={"outcome": outcome})],
        history=[],
        created_at=datetime(2026, 11, 2, tzinfo=UTC),
    )


class FakeWriter:
    def __init__(self, reply="", error=None):
        self.reply, self.error, self.calls = reply, error, []

    def write(self, *, system, prompt):
        self.calls.append((system, prompt))
        if self.error:
            raise self.error
        return self.reply


def service(writer):
    return ReporterMessageService(pool=None, writer=writer, app_url=APP_URL)


def test_prompt_never_carries_the_reporter_or_their_words():
    prompt = build_prompt(facts_of(report(), APP_URL))
    for private in ("Ayesha", "01712345678", "ayesha@example.com", "Rahim", "house 12"):
        assert private not in prompt
    assert "Dhanmondi Lake" in prompt and "RPT-012" in prompt and "resolved" in prompt


def test_template_names_the_report_lake_and_link_in_both_languages():
    text = template_message(facts_of(report(), APP_URL))
    assert "আপনার রিপোর্ট RPT-012 (Dhanmondi Lake)" in text
    assert "Your report RPT-012 (Dhanmondi Lake): The problem has been fixed." in text
    assert text.endswith(f"{APP_URL}/explore?report=RPT-012")


async def test_uses_the_ai_draft_when_it_names_the_report_lake_and_link():
    link = f"{APP_URL}/explore?report=RPT-012"
    writer = FakeWriter(
        f"ধন্যবাদ! RPT-012, Dhanmondi Lake পরিষ্কার হয়েছে।\nThanks! RPT-012 at Dhanmondi Lake is clean.\n{link}"
    )
    out = await service(writer).draft_for(report())
    assert out.source == "ai"
    assert out.message == writer.reply
    assert len(writer.calls) == 1


async def test_falls_back_when_the_draft_drops_the_link_or_lake():
    out = await service(FakeWriter("Your lake is clean now, thanks!")).draft_for(report())
    assert out.source == "template"
    assert "RPT-012" in out.message


async def test_falls_back_when_gemini_fails_or_is_not_configured():
    failed = await service(FakeWriter(error=RuntimeError("quota"))).draft_for(report(stage="action_taken"))
    assert failed.source == "template"
    assert "Our field team is working on it." in failed.message
    unset = await service(None).draft_for(report(stage="verified"))
    assert unset.source == "template"


def test_more_residents_are_counted_but_never_named():
    many = report(stage="action_taken").model_copy(
        update={
            "followers": [
                Follower(name="Rina Akter", contact="01812345678", email=None, description="Bigger now, near gate 3"),
                Follower(name=None, contact=None, email=None, description="Smells bad"),
            ]
        }
    )
    facts = facts_of(many, APP_URL)
    assert facts.residents == 3
    prompt = build_prompt(facts)
    assert "Residents who reported this problem: 3" in prompt
    for private in ("Rina", "01812345678", "gate 3", "Smells"):
        assert private not in prompt
    text = template_message(facts)
    assert "3 জন বাসিন্দা" in text and "3 residents reported this problem." in text
    # One resident: the template says nothing about a count.
    assert "residents reported" not in template_message(facts_of(report(), APP_URL))
