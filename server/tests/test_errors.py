import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.core.errors import Conflict, Forbidden, NotFound, Unauthorized, register_error_handlers
from app.schemas.limits import EstimateMoney, PositiveMoney


class Reason(BaseModel):
    reason: str = Field(min_length=5)


class Spending(BaseModel):
    amount: PositiveMoney
    estimate: EstimateMoney | None = None


@pytest.fixture
async def http():
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/forbidden")
    async def forbidden():
        raise Forbidden("Only the manager can do that.")

    @app.get("/missing")
    async def missing():
        raise NotFound("No such task.")

    @app.get("/unauthorized")
    async def unauthorized():
        raise Unauthorized("Sign in first.")

    @app.get("/conflict")
    async def conflict():
        raise Conflict("This person still has open tasks.", details={"open_tasks": ["TL-001", "TL-004"]})

    @app.get("/boom")
    async def boom():
        raise RuntimeError("password=hunter2 was in this message")

    @app.post("/reject")
    async def reject(body: Reason):
        return body

    @app.post("/spend")
    async def spend(body: Spending):
        return body

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_forbidden_is_403_with_a_plain_message(http):
    response = await http.get("/forbidden")
    assert response.status_code == 403
    assert response.json() == {"error": {"code": "forbidden", "message": "Only the manager can do that."}}


async def test_not_found_is_404(http):
    response = await http.get("/missing")
    assert response.status_code == 404 and response.json()["error"]["code"] == "not_found"


async def test_unauthorized_asks_for_a_bearer_token(http):
    response = await http.get("/unauthorized")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_conflict_carries_details_such_as_the_open_tasks(http):
    response = await http.get("/conflict")
    assert response.status_code == 409
    assert response.json()["error"]["details"] == {"open_tasks": ["TL-001", "TL-004"]}


async def test_invalid_input_lists_each_field(http):
    response = await http.post("/reject", json={"reason": "no"})
    body = response.json()["error"]
    assert response.status_code == 422 and body["code"] == "validation_error"
    assert body["details"][0]["field"] == "reason"


@pytest.mark.parametrize(
    "body, code, message",
    [
        ({"amount": 0}, "amount_needed", "Enter an amount above zero."),
        ({"amount": -5}, "amount_needed", "Enter an amount above zero."),
        ({"amount": 5, "estimate": -1}, "estimate_negative", "The estimate cannot be negative."),
        # Anything else about an amount, or more than one problem at once, keeps the general answer and its list.
        ({"amount": 2_000_000_000}, "validation_error", "Some fields are not valid."),
        ({"amount": "a lot"}, "validation_error", "Some fields are not valid."),
        ({"amount": 0, "estimate": -1}, "validation_error", "Some fields are not valid."),
    ],
)
async def test_an_amount_that_is_too_low_is_refused_in_words_a_person_can_use(http, body, code, message):
    response = await http.post("/spend", json=body)
    error = response.json()["error"]
    assert (response.status_code, error["code"], error["message"]) == (422, code, message)
    assert {problem["field"] for problem in error["details"]} <= {"amount", "estimate"}


async def test_a_path_that_does_not_exist_uses_the_same_shape(http):
    response = await http.get("/nope")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "That address does not exist."}}


async def test_a_wrong_method_is_405_in_the_same_shape(http):
    response = await http.post("/missing")
    assert response.status_code == 405 and response.json()["error"]["code"] == "method_not_allowed"


async def test_an_unexpected_failure_is_500_and_leaks_nothing(http):
    response = await http.get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text
