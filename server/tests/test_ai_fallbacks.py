"""The assistant's fallbacks: several Gemini keys tried in turn, then the local model on Ollama, then the browser's
rule-based helper. No network: Gemini is a fake, and Ollama is an httpx mock transport."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pytest
from google.genai import errors

from app.core.config import Settings
from app.integrations.embeddings import DIMENSIONS, GeminiEmbedder
from app.integrations.gemini import AssistantPlan, GeminiAssistantClient
from app.integrations.gemini_keys import GeminiKeys, is_key_problem
from app.integrations.ollama import OllamaAssistantClient
from app.schemas.assistant import AskIn
from app.schemas.team import Member
from app.services.assistant import AssistantService, _MemberRateLimiter


def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


def api_error(code, status="RESOURCE_EXHAUSTED", message="quota"):
    return errors.APIError(code, {"error": {"code": code, "status": status, "message": message}})


def unique_keys(*names):
    """Keys no other test uses: which key last worked is remembered per list of keys, for the whole process."""
    run = uuid4().hex[:8]
    return [f"{name}-{run}" for name in names]


class Calls:
    """A fake client per key that answers with the next scripted reply (an exception is raised)."""

    def __init__(self, replies_by_key):
        self.replies = {key: list(replies) for key, replies in replies_by_key.items()}
        self.used = []

    def make_client(self, key):
        def generate_content(*, model, contents, config):
            self.used.append(key)
            reply = self.replies[key].pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        return SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content, embed_content=generate_content)
        )


# --- the list of keys ----------------------------------------------------------------------------------------------


def test_the_key_list_is_the_main_key_then_the_fallback_keys_without_blanks_or_repeats():
    assert settings(gemini_api_key=" a ", gemini_fallback_api_keys="b, a,,c ").gemini_api_key_chain == ["a", "b", "c"]
    assert settings(gemini_fallback_api_keys="b").gemini_api_key_chain == ["b"]
    assert settings().gemini_api_key_chain == []


def test_fallback_keys_alone_are_enough_to_turn_gemini_on():
    assert GeminiAssistantClient.from_settings(settings(gemini_fallback_api_keys="b")) is not None
    assert GeminiAssistantClient.from_settings(settings()) is None


def test_quota_and_a_refused_key_move_on_but_other_errors_do_not():
    assert is_key_problem(api_error(429))
    assert is_key_problem(api_error(403, "PERMISSION_DENIED", "denied"))
    assert is_key_problem(api_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key."))
    assert not is_key_problem(api_error(400, "INVALID_ARGUMENT", "bad request"))
    assert not is_key_problem(api_error(503, "UNAVAILABLE", "overloaded"))
    assert not is_key_problem(ValueError("not JSON"))


def test_a_key_out_of_quota_hands_the_request_to_the_next_key_which_is_then_tried_first():
    one, two = unique_keys("one", "two")
    calls = Calls({one: [api_error(429)], two: ["first answer", "second answer"]})
    keys = GeminiKeys([one, two], model="m", make_client=calls.make_client)
    assert keys.call(lambda c: c.models.generate_content(model="m", contents="q", config=None)) == "first answer"
    assert keys.call(lambda c: c.models.generate_content(model="m", contents="q", config=None)) == "second answer"
    assert calls.used == [one, two, two]  # the second request did not spend a call on the key that ran out


def test_an_error_another_key_cannot_fix_is_raised_without_trying_the_next_key():
    one, two = unique_keys("one", "two")
    calls = Calls({one: [api_error(503, "UNAVAILABLE", "overloaded")], two: ["unused"]})
    keys = GeminiKeys([one, two], model="m", make_client=calls.make_client)
    with pytest.raises(errors.APIError):
        keys.call(lambda c: c.models.generate_content(model="m", contents="q", config=None))
    assert calls.used == [one]


def test_when_every_key_is_out_the_last_error_is_raised_after_one_try_each():
    one, two, three = unique_keys("one", "two", "three")
    calls = Calls({one: [api_error(429)], two: [api_error(429)], three: [api_error(429)]})
    keys = GeminiKeys([one, two, three], model="m", make_client=calls.make_client)
    with pytest.raises(errors.APIError) as raised:
        keys.call(lambda c: c.models.generate_content(model="m", contents="q", config=None))
    assert raised.value.code == 429 and calls.used == [one, two, three]


def test_no_keys_at_all_is_a_mistake():
    with pytest.raises(ValueError):
        GeminiKeys(["", " "], model="m")


def test_the_assistant_planner_answers_with_the_second_key():
    one, two = unique_keys("one", "two")
    plan = AssistantPlan(sql="SELECT id FROM assistant.tasks LIMIT 5", title="Tasks")
    calls = Calls({one: [api_error(429)], two: [SimpleNamespace(parsed=plan, text="")]})
    client = GeminiAssistantClient(api_key=[one, two], make_client=calls.make_client)
    assert client.plan(role="manager", redacted_question="My tasks?", param_names=[], history=[]) == plan
    assert calls.used == [one, two]


def test_an_embedding_batch_moves_to_the_next_key_before_waiting():
    one, two = unique_keys("one", "two")
    reply = SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0] * DIMENSIONS)])
    calls = Calls({one: [api_error(429)], two: [reply]})
    sleeps = []
    embedder = GeminiEmbedder(api_key=[one, two], make_client=calls.make_client, sleep=sleeps.append)
    assert len(embedder.embed_query("q")) == DIMENSIONS
    assert sleeps == [] and calls.used == [one, two]


# --- the local model on Ollama --------------------------------------------------------------------------------------

PLAN_JSON = {
    "sql": "SELECT count(*) AS tasks FROM assistant.tasks LIMIT 1",
    "title": "Tasks",
    "answer": "You have {first.tasks} tasks.",
    "empty_answer": "No tasks.",
    "display": "number",
    "columns": ["Tasks"],
    "doc_query": "",
    "refusal": "",
}


def ollama_replying(reply: dict, seen: list):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(reply)}})

    return httpx.MockTransport(handler)


def test_ollama_is_off_without_a_url():
    assert OllamaAssistantClient.from_settings(settings()) is None
    client = OllamaAssistantClient.from_settings(settings(ollama_url="http://host.docker.internal:11434/"))
    assert client.url == "http://host.docker.internal:11434" and client.model == "terralink-qwen"


def test_the_local_model_gets_the_same_redacted_prompt_and_its_reply_becomes_a_plan():
    seen = []
    client = OllamaAssistantClient(url="http://ollama:11434", transport=ollama_replying(PLAN_JSON, seen))
    plan = client.plan(
        role="coordinator",
        redacted_question="How many tasks does :person_1 have?",
        param_names=["person_1"],
        history=[],
    )
    assert plan == AssistantPlan(**PLAN_JSON)
    body = seen[0]
    assert body["model"] == "terralink-qwen" and body["format"] == "json" and body["stream"] is False
    system, user = body["messages"][0]["content"], body["messages"][1]["content"]
    assert (
        "Caller role: coordinator." in system
        and "assistant.tasks(" in system
        and "Reply with one JSON object" in system
    )
    assert "How many tasks does :person_1 have?" in user and "person_1" in user


def test_a_refusal_beside_a_documents_question_is_dropped():
    seen = []
    reply = {**PLAN_JSON, "sql": "", "doc_query": "Water Act wetland filling", "refusal": "Outside TerraLink."}
    client = OllamaAssistantClient(url="http://ollama:11434", transport=ollama_replying(reply, seen))
    plan = client.plan(role="coordinator", redacted_question="What does the Water Act say?", param_names=[], history=[])
    assert plan.doc_query == "Water Act wetland filling" and plan.refusal == ""


def test_a_reply_that_is_not_a_plan_is_an_error():
    seen = []
    client = OllamaAssistantClient(url="http://ollama:11434", transport=ollama_replying({"display": "chart"}, seen))
    with pytest.raises(ValueError):
        client.plan(role="manager", redacted_question="q", param_names=[], history=[])


# --- the order: Gemini, then the local model, then the browser -----------------------------------------------------


def member(role="manager") -> Member:
    return Member(
        id=uuid4(),
        auth_user_id=uuid4(),
        name="Test",
        initials="TT",
        email="t@terralink.test",
        job_title="T",
        app_role=role,
        can_sign_in=True,
        deactivated=False,
        availability="available",
        capacity=4,
    )


class Failing:
    def __init__(self):
        self.calls = 0

    def plan(self, **kwargs):
        self.calls += 1
        raise errors.APIError(429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "every key is out"}})


class Answering:
    def __init__(self):
        self.questions = []

    def plan(self, **kwargs):
        self.questions.append(kwargs["redacted_question"])
        return AssistantPlan(**PLAN_JSON)


async def ask(service, question="How many tasks does Nusrat Jahan have?"):
    with (
        patch("app.services.assistant.AssistantRepository.create_conversation", new=AsyncMock(return_value=uuid4())),
        patch(
            "app.services.assistant.AssistantRepository.known_pii",
            new=AsyncMock(return_value=[{"name": "Nusrat Jahan", "email": "n@t.org", "contact": "01911223344"}]),
        ),
        patch("app.services.assistant.AssistantRepository.add_message", new=AsyncMock(return_value=1)),
    ):
        return await service.ask(member(), AskIn(question=question))


async def rows(_member, _sql, _params):
    return [{"tasks": 3}]


def service(planner, local_planner, **values):
    return AssistantService(
        AsyncMock(),
        settings(assistant_db_password="x" * 20, **values),
        planner=planner,
        local_planner=local_planner,
        executor=rows,
        rate_limiter=_MemberRateLimiter(max_requests=50),
    )


async def test_when_gemini_fails_the_local_model_answers_and_google_is_not_named():
    gemini, local = Failing(), Answering()
    answer = await ask(service(gemini, local))
    assert gemini.calls == 1 and answer.fallback is False and answer.row_count == 1
    assert answer.processed_by_google is False
    assert local.questions and "Nusrat" not in local.questions[0]  # the same redaction as for Gemini


async def test_gemini_answers_first_when_it_can():
    gemini, local = Answering(), Answering()
    answer = await ask(service(gemini, local))
    assert gemini.questions and not local.questions
    assert answer.processed_by_google is True


async def test_when_both_fail_the_browser_helper_answers():
    answer = await ask(service(Failing(), Failing()))
    assert answer.fallback is True


async def test_the_local_model_alone_is_enough_to_turn_the_assistant_on():
    local = Answering()
    svc = AssistantService(
        AsyncMock(),
        settings(assistant_db_password="x" * 20, ollama_url="http://ollama:11434"),
        local_planner=local,
        executor=rows,
        rate_limiter=_MemberRateLimiter(max_requests=50),
    )
    assert svc.planner is None
    answer = await ask(svc)
    assert answer.fallback is False and local.questions


async def test_ollama_not_running_falls_through_to_the_browser_helper():
    def refuse(request):
        raise httpx.ConnectError("connection refused", request=request)

    local = OllamaAssistantClient(url="http://ollama:11434", transport=httpx.MockTransport(refuse))
    answer = await ask(service(Failing(), local))
    assert answer.fallback is True
