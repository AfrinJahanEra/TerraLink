"""Nothing personal leaves through MCP: no resident's name, phone, email, words or exact location, no staff email,
and no task notes. The fakes hold all of these (tests/mcp_fakes.py), so a tool that let one through would fail here.
"""

import json

from pydantic import BaseModel

from app.mcp import schemas
from tests.mcp_fakes import REPORT_TEXT, REPORTER_EMAIL, REPORTER_NAME, REPORTER_PHONE

PRIVATE_VALUES = [
    REPORTER_NAME,
    REPORTER_PHONE,
    REPORTER_EMAIL,
    REPORT_TEXT,
    "gate code 4411",  # a task's description
    "@example.org",  # any team member's email
    "23.7901",  # where the resident stood
]
PRIVATE_FIELDS = {"email", "phone", "contact", "reporter", "description", "latitude", "longitude", "comments"}

EVERY_CALL = [
    ("get_lake_info", {}),
    ("get_lake_info", {"lake": "gulshan"}),
    ("get_satellite_analysis", {"lake": "gulshan"}),
    ("get_waste_detection", {"lake": "gulshan", "include_oil": True}),
    ("get_project_tasks", {"include_finished": True}),
    ("get_project_costs", {}),
    ("get_project_costs", {"lake": "gulshan"}),
]


def field_names(model: type[BaseModel]) -> set[str]:
    names = set()
    for name, info in model.model_fields.items():
        names.add(name)
        for kind in getattr(info.annotation, "__args__", ()) + (info.annotation,):
            if isinstance(kind, type) and issubclass(kind, BaseModel):
                names |= field_names(kind)
    return names


def schema_properties(schema: dict) -> set[str]:
    found = set(schema.get("properties", {}))
    for definition in schema.get("$defs", {}).values():
        found |= set(definition.get("properties", {}))
    return found


async def test_no_tool_sends_out_anything_personal(mcp_app):
    async with mcp_app.session(mcp_app.key()) as session:
        for tool, arguments in EVERY_CALL:
            result = await session.call_tool(tool, arguments)
            assert not result.is_error, (tool, result.content)
            sent = json.dumps(result.structured_content, ensure_ascii=False) + "".join(
                block.text for block in result.content if hasattr(block, "text")
            )
            for value in PRIVATE_VALUES:
                assert value not in sent, (tool, value)


async def test_the_output_schemas_have_no_field_for_personal_data(mcp_app):
    async with mcp_app.session(mcp_app.key()) as session:
        tools = (await session.list_tools()).tools
    for tool in tools:
        assert not schema_properties(tool.output_schema) & PRIVATE_FIELDS, tool.name


def test_the_allow_list_models_have_no_field_for_personal_data():
    models = [value for value in vars(schemas).values() if isinstance(value, type) and issubclass(value, BaseModel)]
    assert len(models) >= 10
    for model in models:
        if model is BaseModel:
            continue
        assert not field_names(model) & PRIVATE_FIELDS, model.__name__
