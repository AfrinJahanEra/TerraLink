"""The /docs page's own rules, with no database: when it is open, how its text is written, how a team photo is cut."""

import io
import json
import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import APIRouter, FastAPI
from PIL import Image

from app.core.errors import Invalid
from app.services.docs import (
    DEFAULTS_FILE,
    PHOTO_EDGE,
    REQUIRED_SECTION,
    access_state,
    api_groups,
    load_defaults,
    model_files,
    slug,
    team_photo,
)

ROOT = DEFAULTS_FILE.parents[3]  # the repository
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
ID = re.compile(r"^[a-z][a-z0-9-]{1,40}$")  # the same rule as the table's check constraint
LIVE_BLOCKS = {"stats", "features", "models", "api", "team"}


# --- who may read it, and when -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "enabled, start, end, expected",
    [
        (True, None, None, "open"),  # on, no dates: open to everyone
        (False, None, None, "off"),
        (False, NOW - HOUR, NOW + HOUR, "off"),  # off wins over a window that includes now
        (True, NOW + HOUR, None, "not_yet"),
        (True, NOW + HOUR, NOW + 2 * HOUR, "not_yet"),
        (True, None, NOW - HOUR, "ended"),
        (True, NOW - 2 * HOUR, NOW - HOUR, "ended"),
        (True, NOW - HOUR, NOW + HOUR, "open"),  # inside the window
        (True, NOW - HOUR, None, "open"),  # started, no end
        (True, None, NOW + HOUR, "open"),  # no start, not ended
        (True, NOW, NOW + HOUR, "open"),  # the start is inclusive
        (True, NOW - HOUR, NOW, "ended"),  # the end is exclusive: at that moment it is closed
    ],
)
def test_the_page_is_open_only_when_it_is_on_and_inside_its_window(enabled, start, end, expected):
    assert access_state(enabled, start, end, NOW) == expected


# --- section addresses -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "title, taken, expected",
    [
        ("Go-to-market plan", set(), "go-to-market-plan"),
        ("  Q&A  ", set(), "q-a"),
        ("Roadmap", {"roadmap"}, "roadmap-2"),
        ("Roadmap", {"roadmap", "roadmap-2"}, "roadmap-3"),
        ("2027 plan", set(), "section-2027-plan"),  # an address must start with a letter
        ("বাংলা", set(), "section"),  # nothing usable left: still a valid address
    ],
)
def test_a_section_address_comes_from_its_title_and_is_never_one_that_exists(title, taken, expected):
    result = slug(title, taken)
    assert result == expected and ID.match(result)


def test_a_very_long_title_still_makes_a_valid_address():
    assert ID.match(slug("A " * 80, set()))


# --- the written defaults ----------------------------------------------------------------------------------------------


def test_the_defaults_are_a_complete_pitch_deck_and_technical_document():
    content = load_defaults()
    sections = content["sections"]
    ids = [section["id"] for section in sections]
    assert len(ids) == len(set(ids)) and all(ID.match(i) for i in ids)
    assert {section["group"] for section in sections} == {"pitch", "technical"}
    pitch = {s["id"] for s in sections if s["group"] == "pitch"}
    technical = {s["id"] for s in sections if s["group"] == "technical"}
    assert {
        "problem",
        "solution",
        "why-now",
        "product-demo",
        "market",
        "business-model",
        "traction",
        "competition",
    } <= pitch
    assert {"unique-advantage", "go-to-market", REQUIRED_SECTION, "vision"} <= pitch
    assert {"overview", "feature-matrix", "architecture", "data-flow", "tech-stack", "api", "data-layer"} <= technical
    assert {"ai-layer", "roadmap", "performance", "security", "analytics", "changelog"} <= technical
    assert all(section["title"].strip() and section["body"].strip() for section in sections)


def test_the_team_section_shows_the_team_and_the_api_section_lists_the_endpoints():
    bodies = {section["id"]: section["body"] for section in load_defaults()["sections"]}
    assert "```live:team" in bodies[REQUIRED_SECTION]
    assert "```live:api" in bodies["api"] and "```live:features" in bodies["feature-matrix"]
    assert "```live:stats" in bodies["traction"] and "```live:models" in bodies["ai-layer"]


def test_every_special_block_in_the_defaults_is_one_the_page_knows():
    for section in load_defaults()["sections"]:
        for kind in re.findall(r"^```live:(\w+)", section["body"], flags=re.M):
            assert kind in LIVE_BLOCKS, f"{section['id']}: ```live:{kind}"
        assert section["body"].count("```") % 2 == 0, f"{section['id']} has an unclosed code fence"


def test_every_diagram_is_boxes_and_arrows_the_page_can_draw():
    drawn = 0
    for section in load_defaults()["sections"]:
        for block in re.findall(r"^```diagram\n(.*?)^```", section["body"], flags=re.M | re.S):
            drawn += 1
            for line in filter(None, (row.strip() for row in block.splitlines())):
                assert line == "|" or all(box.strip() for box in line.split("->")), f"{section['id']}: {line!r}"
    assert drawn >= 4  # the solution, the go-to-market plan, the architecture and the data flow


def test_the_app_ships_the_same_defaults_for_when_there_is_no_server():
    app_copy = ROOT / "app" / "src" / "features" / "docs" / "defaultDocs.json"
    assert json.loads(app_copy.read_text(encoding="utf-8")) == json.loads(DEFAULTS_FILE.read_text(encoding="utf-8")), (
        "server/app/services/docs_defaults.json and app/src/features/docs/defaultDocs.json must be the same file"
    )


def test_the_built_in_team_has_names_and_roles_but_no_made_up_contact_details():
    team = load_defaults()["team"]
    assert team and all(person["name"].strip() and person["role"].strip() for person in team)
    assert not any("email" in person or "photo" in person for person in team)


# --- the team photo ----------------------------------------------------------------------------------------------------


def photo_bytes(size, fmt="PNG", color="teal"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, fmt)
    return out.getvalue()


@pytest.mark.parametrize("size", [(900, 600), (600, 900), (320, 320), (90, 40), (4000, 3000)])
def test_every_photo_becomes_the_same_square_whatever_it_started_as(size):
    stored = team_photo(photo_bytes(size))
    image = Image.open(io.BytesIO(stored))
    assert image.format == "JPEG" and image.size == (PHOTO_EDGE, PHOTO_EDGE)
    assert len(stored) < 200_000  # the table's size limit


def test_a_portrait_is_cut_around_the_upper_middle_where_the_face_is():
    # Top third white, the rest black: a face-high crop keeps more white than a centred one would.
    tall = Image.new("RGB", (400, 1000), "black")
    tall.paste(Image.new("RGB", (400, 330), "white"), (0, 0))
    out = io.BytesIO()
    tall.save(out, "PNG")
    cropped = Image.open(io.BytesIO(team_photo(out.getvalue()))).convert("L")
    assert cropped.getpixel((160, 5)) > 200  # the top of the square is still the white part


def test_the_stored_photo_carries_no_metadata():
    source = Image.new("RGB", (500, 500), "teal")
    exif = Image.Exif()
    exif[0x010F] = "SomePhone Inc."
    out = io.BytesIO()
    source.save(out, "JPEG", exif=exif)
    stored = Image.open(io.BytesIO(team_photo(out.getvalue())))
    assert not stored.getexif()


@pytest.mark.parametrize("raw", [b"", b"just some text", b"GIF89a" + b"\x00" * 40, b"\xff\xd8\xff garbage"])
def test_something_that_is_not_a_photo_is_refused(raw):
    with pytest.raises(Invalid):
        team_photo(raw)


# --- the live half, read from the running system ----------------------------------------------------------------------


def test_the_endpoint_list_comes_from_the_apis_own_routes_and_says_who_may_call_each():
    app = FastAPI()
    for prefix, tag in (("/api/v1/public/sites", "public"), ("/api/v1/tasks", "tasks"), ("/api/v1/admin/docs", "docs")):
        router = APIRouter(prefix=prefix, tags=[tag])

        @router.get("")
        async def listing():
            """Lists things.

            More detail that the page does not need."""

        app.include_router(router)

    @app.get("/health", tags=["health"])
    async def health():
        return {}

    groups, total, public = api_groups(app)
    by_tag = {group.tag: group.endpoints for group in groups}
    assert [group.tag for group in groups] == sorted(by_tag)
    assert total == 4 and public == 2  # the public route and /health
    assert by_tag["public"][0].access == "public" and by_tag["tasks"][0].access == "signed in"
    assert by_tag["docs"][0].access == "admin" and by_tag["health"][0].path == "/health"
    assert by_tag["tasks"][0].summary == "Lists things."  # the first line of the description only


def test_the_models_are_the_onnx_files_actually_on_disk(tmp_path):
    (tmp_path / "waste" / "rfdetr").mkdir(parents=True)
    (tmp_path / "waste" / "rfdetr" / "model.onnx").write_bytes(b"x" * 2_500_000)
    (tmp_path / "notes.txt").write_text("not a model")
    (tmp_path / "sat").mkdir()
    (tmp_path / "sat" / "segformer_b0.onnx").write_bytes(b"x" * 1_000_000)
    found = {m.file: m for m in model_files(tmp_path)}
    assert set(found) == {"model.onnx", "segformer_b0.onnx"}
    assert (found["model.onnx"].name, found["model.onnx"].folder, found["model.onnx"].size_mb) == (
        "rfdetr",
        "waste",
        2.5,
    )
    assert (found["segformer_b0.onnx"].name, found["segformer_b0.onnx"].folder) == ("segformer_b0", "sat")
    assert model_files(tmp_path / "missing") == []  # a server with no models still serves the page
