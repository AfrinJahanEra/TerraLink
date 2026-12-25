"""How the assistant uses the document library beside its database queries (docs/DOCUMENT_SEARCH.md).

The planner and the library are fakes. What is checked is the routing, and the privacy rule that matters most here: a row of
the TerraLink database never goes into a document call, and a person's name reaches it only as a placeholder."""

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.integrations.gemini import AssistantPlan, build_system_prompt
from app.schemas.assistant import AskIn
from app.schemas.documents import Citation, DocumentAnswer
from app.services.assistant import AssistantService, _MemberRateLimiter
from tests.test_assistant import _member

FOUND = DocumentAnswer(
    text="A lake may not be filled without a permit [1].",
    found=True,
    citations=[
        Citation(
            n=1, chunk_id=7, document_id=uuid4(), title="Water Act 2013", page_start=14, page_end=14, excerpt="A lake…"
        )
    ],
)


class FakeLibrary:
    def __init__(self, answer=FOUND, error=None):
        self.reply, self.error, self.calls = answer, error, []

    async def answer(self, question, search_text=None):
        self.calls.append((question, search_text))
        if self.error:
            raise self.error
        return self.reply


class Planner:
    def __init__(self, plan):
        self.reply = plan

    def plan(self, **_kwargs):
        return self.reply


def service(plan, library, rows=None):
    ran = []

    async def executor(_member, sql, _params):
        ran.append(sql)
        return rows if rows is not None else []

    svc = AssistantService(
        AsyncMock(),
        Settings(_env_file=None, gemini_api_key="k", assistant_db_password="x" * 20),
        planner=Planner(plan),
        executor=executor,
        rate_limiter=_MemberRateLimiter(max_requests=10),
        documents=library,
    )
    return svc, ran


async def ask(svc, question, role="manager", people=()):
    with (
        patch("app.services.assistant.AssistantRepository.create_conversation", new=AsyncMock(return_value=uuid4())),
        patch("app.services.assistant.AssistantRepository.known_pii", new=AsyncMock(return_value=list(people))),
        patch("app.services.assistant.AssistantRepository.add_message", new=AsyncMock(return_value=1)),
    ):
        return await svc.ask(_member(role), AskIn(question=question))


async def test_a_question_about_a_law_is_answered_from_the_documents_without_touching_the_database():
    library = FakeLibrary()
    svc, ran = service(AssistantPlan(doc_query="permit to fill a lake", title="Water Act"), library)
    out = await ask(svc, "What does the Water Act say about filling a lake?")
    assert out.display == "document" and out.document == FOUND and out.access == "public"
    assert ran == [] and out.row_count == 0
    assert library.calls == [("What does the Water Act say about filling a lake?", "permit to fill a lake")]


async def test_a_question_needing_both_gets_the_records_and_the_documents_as_two_answers():
    library = FakeLibrary()
    plan = AssistantPlan(
        sql="SELECT id FROM assistant.tasks LIMIT 10",
        doc_query="cleanup rules",
        title="Tasks",
        answer="{row_count} tasks.",
    )
    svc, ran = service(plan, library, rows=[{"id": "TL-001"}])
    out = await ask(svc, "List my tasks and what the guide says about cleanup")
    assert ran and out.row_count == 1 and out.sources == ["TL-001"] and out.access == "confidential"
    assert out.document == FOUND  # beside the records, not mixed into their sentence
    assert "Water Act" not in out.lines[0]


async def test_a_records_question_never_asks_the_library():
    library = FakeLibrary()
    svc, _ = service(
        AssistantPlan(sql="SELECT id FROM assistant.tasks LIMIT 5", title="Tasks", answer="{row_count}."),
        library,
        rows=[{"id": "TL-001"}],
    )
    out = await ask(svc, "List my tasks")
    assert out.document is None and library.calls == []


async def test_a_declined_records_part_is_said_beside_a_documents_answer():
    plan = AssistantPlan(
        doc_query="budget rules", refusal="Budgets are not available to a coordinator.", title="Budget"
    )
    out = await ask(
        service(plan, FakeLibrary())[0], "What are the budgets and what do the rules say?", role="coordinator"
    )
    assert out.lines == ["Budgets are not available to a coordinator."] and out.access == "denied"
    assert out.document == FOUND


async def test_a_question_neither_path_can_answer_is_still_refused():
    out = await ask(service(AssistantPlan(refusal="Not something I can answer."), FakeLibrary())[0], "What is 2+2?")
    assert out.display == "refusal" and out.document is None and out.access == "denied"


async def test_without_a_library_a_documents_question_falls_back_to_the_old_refusal():
    svc, _ = service(AssistantPlan(doc_query="permit", refusal="Outside TerraLink."), None)
    out = await ask(svc, "What does the Water Act say?")
    assert out.display == "refusal" and out.lines == ["Outside TerraLink."]


async def test_a_failing_library_does_not_lose_the_records_answer():
    plan = AssistantPlan(
        sql="SELECT id FROM assistant.tasks LIMIT 5", doc_query="x", title="Tasks", answer="{row_count}."
    )
    out = await ask(
        service(plan, FakeLibrary(error=RuntimeError("boom")), rows=[{"id": "TL-001"}])[0], "tasks and rules"
    )
    assert out.row_count == 1 and out.document.found is False
    assert "temporarily unavailable" in out.document.text


async def test_a_name_reaches_the_library_only_as_a_placeholder_and_no_row_reaches_it_at_all():
    library = FakeLibrary()
    plan = AssistantPlan(
        sql="SELECT id, description FROM assistant.reports LIMIT 5",
        doc_query="oil spill rules",
        title="R",
        answer="{row_count}.",
    )
    people = [{"name": "Secret Resident", "email": "resident@secret.bd", "contact": "01855667788"}]
    svc, _ = service(plan, library, rows=[{"id": "RPT-007", "description": "TOP_SECRET_ROW_VALUE_999"}])
    await ask(svc, "Did Secret Resident report oil, and what are the oil spill rules?", people=people)
    sent = repr(library.calls)
    assert "Secret Resident" not in sent and "TOP_SECRET_ROW_VALUE_999" not in sent and "RPT-007" not in sent
    assert ":person_1" in library.calls[0][0]


def test_the_planner_is_told_about_the_documents_for_every_role():
    for role in ("admin", "manager", "coordinator"):
        prompt = build_system_prompt(role)
        assert "doc_query" in prompt and "Never put TerraLink data or names in `doc_query`" in prompt


@pytest.mark.parametrize("field", ["doc_query"])
def test_an_old_plan_without_the_new_field_still_loads(field):
    assert getattr(AssistantPlan.model_validate_json('{"sql": "", "refusal": "no"}'), field) == ""
