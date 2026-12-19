"""The /docs page's own rules, with no database: when it is open, how its text is written, how a team photo is cut."""

import io
import json
import re
from datetime import UTC, datetime, timedelta, timezone

import pytest
from fastapi import APIRouter, FastAPI
from PIL import Image

from app.core.errors import Invalid
from app.services.docs import (
    ACTIVITY_SERIES,
    DEFAULTS_FILE,
    PHOTO_EDGE,
    REQUIRED_SECTION,
    access_state,
    activity_window,
    api_groups,
    load_defaults,
    model_files,
    outdated_defaults,
    slug,
    team_photo,
    text_fingerprint,
    weekly_activity,
)

ROOT = DEFAULTS_FILE.parents[3]  # the repository
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
ID = re.compile(r"^[a-z][a-z0-9-]{1,40}$")  # the same rule as the table's check constraint
LIVE_BLOCKS = {"stats", "features", "models", "api", "team", "status", "activity"}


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


FLOW_LINE = {
    "columns": re.compile(r"^columns?\s+\S"),
    "lane": re.compile(r"^lane\s+\S"),
    "box": re.compile(r"^(\d{1,2})\s+([A-Za-z][\w-]*)\s*(\[\[.+\]\]|\(\[.+\]\)|\[.+\]|\{.+\})$"),
    "arrow": re.compile(r"^([A-Za-z][\w-]*)\s*(?:-->|-\.->)\s*(?:\|[^|]*\|\s*)?([A-Za-z][\w-]*)$"),
}


def test_every_diagram_is_boxes_and_arrows_the_page_can_draw():
    """The same rules as app/src/features/docs/parseFlow.js: every line is understood, and every arrow joins two boxes."""
    for section in load_defaults()["sections"]:
        for block in re.findall(r"^```diagram\n(.*?)^```", section["body"], flags=re.M | re.S):
            for line in filter(None, (row.strip() for row in block.splitlines())):
                assert line == "|" or all(box.strip() for box in line.split("->")), f"{section['id']}: {line!r}"
    flows = 0
    for section in load_defaults()["sections"]:
        for block in re.findall(r"^```flow\n(.*?)^```", section["body"], flags=re.M | re.S):
            flows += 1
            boxes, cells, arrows, lane = set(), set(), [], -1
            for line in filter(None, (row.strip() for row in block.splitlines())):
                kind = next((name for name, rule in FLOW_LINE.items() if rule.match(line)), None)
                assert kind, f"{section['id']}: not understood: {line!r}"
                if kind == "lane":
                    lane += 1
                elif kind == "box":
                    column, name = FLOW_LINE["box"].match(line).group(1, 2)
                    assert 1 <= int(column) <= 12 and name not in boxes and (lane, column) not in cells, (
                        f"{section['id']}: {line!r}"
                    )
                    boxes.add(name)
                    cells.add((lane, column))
                elif kind == "arrow":
                    arrows.append(FLOW_LINE["arrow"].match(line).group(1, 2))
            assert boxes and all(a in boxes and b in boxes and a != b for a, b in arrows), section["id"]
    assert flows >= 4  # how it works, the go-to-market plan and the two data flows; the architecture is a clickable map


def test_the_app_ships_the_same_defaults_for_when_there_is_no_server():
    app_copy = ROOT / "app" / "src" / "features" / "docs" / "defaultDocs.json"
    assert json.loads(app_copy.read_text(encoding="utf-8")) == json.loads(DEFAULTS_FILE.read_text(encoding="utf-8")), (
        "server/app/services/docs_defaults.json and app/src/features/docs/defaultDocs.json must be the same file"
    )


def test_the_built_in_team_has_names_and_roles_but_no_made_up_contact_details():
    team = load_defaults()["team"]
    assert team and all(person["name"].strip() and person["role"].strip() for person in team)
    assert all(len(person["role"]) <= 80 for person in team)  # the table's limit, if the admin copies one in
    assert not any("email" in person or "photo" in person for person in team)


def test_every_figures_and_bars_block_is_one_value_and_one_label_a_line():
    found = 0
    for section in load_defaults()["sections"]:
        for kind, block in re.findall(r"^```(figures|bars)\n(.*?)^```", section["body"], flags=re.M | re.S):
            found += 1
            for line in filter(None, (row.strip() for row in block.splitlines())):
                if kind == "bars" and line.startswith("#"):
                    continue  # the chart's caption
                value, sep, label = line.partition("|")
                assert sep and value.strip() and label.strip(), f"{section['id']}: {line!r}"
                if kind == "bars":
                    assert re.search(r"\d", label), f"{section['id']}: a bar needs a number: {line!r}"
    assert found >= 6


# --- updating text that shipped with an older version ------------------------------------------------------------------


def row(section_id, title, body, draft=None):
    return {"id": section_id, "title": title, "body": body, "draft_body": draft}


CONTENT = {
    "sections": [
        {
            "id": "problem",
            "title": "Problem",
            "body": "New text",
            "replaces": [text_fingerprint("Problem", "Old text")],
        },
        {"id": "vision", "title": "Vision", "body": "Same as ever"},
    ]
}


def test_a_section_still_holding_the_old_shipped_text_gets_the_new_text():
    assert outdated_defaults([row("problem", "Problem", "Old text")], CONTENT) == [
        ("problem", "Problem", "New text", "Problem", "Old text")
    ]


@pytest.mark.parametrize(
    "stored",
    [
        row("problem", "Problem", "Old text, edited by the admin"),  # someone changed it: theirs wins
        row("problem", "The problem", "Old text"),  # renamed: theirs too
        row("problem", "Problem", "Old text", draft="A draft in progress"),  # never under someone's draft
        row("problem", "Problem", "New text"),  # already current
        row("vision", "Vision", "Something else"),  # nothing this section replaces
        row("my-own-section", "Mine", "Old text"),  # a section the admin added
    ],
)
def test_text_anyone_has_touched_is_never_replaced(stored):
    assert outdated_defaults([stored], CONTENT) == []


def test_every_replaced_text_is_a_real_fingerprint_and_never_the_current_one():
    for section in load_defaults()["sections"]:
        replaces = section.get("replaces", [])
        assert all(re.fullmatch(r"[0-9a-f]{16}", fp) for fp in replaces), section["id"]
        assert text_fingerprint(section["title"], section["body"]) not in replaces, section["id"]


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


def test_an_endpoint_summary_keeps_a_sentence_that_wraps_and_cuts_a_long_one_at_a_word():
    app = FastAPI()

    @app.post("/api/v1/photos", tags=["media"])
    async def upload():
        """Upload one photo. The answer comes
        back with its id.

        Not this part."""

    @app.get("/api/v1/long", tags=["media"], description="A sentence that goes on and on, " + "word " * 60)
    async def long():
        return {}

    endpoints = {e.path: e.summary for e in api_groups(app)[0][0].endpoints}
    assert endpoints["/api/v1/photos"] == "Upload one photo. The answer comes back with its id."
    long_summary = endpoints["/api/v1/long"]
    assert len(long_summary) <= 160 and long_summary.endswith("word…")


def test_the_app_ships_the_apis_real_endpoint_list_for_when_there_is_no_server():
    from app.main import create_app  # the whole API, every route it serves

    shipped = json.loads((ROOT / "app" / "src" / "features" / "docs" / "apiList.json").read_text(encoding="utf-8"))
    groups, total, public = api_groups(create_app())
    assert (shipped["api"], shipped["api_total"], shipped["api_public"]) == (
        [group.model_dump() for group in groups],
        total,
        public,
    ), "The endpoints changed: run `python -m scripts.export_api_list` in server/ to update the page's copy."


def test_the_app_ships_the_shape_of_each_request_for_the_examples_on_the_page():
    from app.main import create_app
    from scripts.export_api_list import request_shapes

    shipped = json.loads((ROOT / "app" / "src" / "features" / "docs" / "apiList.json").read_text(encoding="utf-8"))
    shapes = request_shapes(create_app())
    assert shipped["requests"] == shapes, "A request changed: run `python -m scripts.export_api_list` in server/."
    report = shapes["POST /api/v1/public/reports"]["body"]
    assert report["kind"] == "json" and {"name": "description", "type": "string", "required": True} in report["fields"]
    assert shapes["POST /api/v1/public/reports/photos"]["body"] == {
        "kind": "form",
        "fields": [{"name": "photo", "type": "file", "required": True}],
    }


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


# --- the weekly activity -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 12, 14, 0, 0, tzinfo=UTC),  # Monday, its first moment
        NOW,  # a Tuesday
        datetime(2026, 12, 20, 23, 59, 59, tzinfo=UTC),  # Sunday, its last second
        datetime(2026, 12, 21, 3, 0, tzinfo=timezone(timedelta(hours=6))),  # Monday in Dhaka, still Sunday in UTC
    ],
)
def test_the_window_is_twelve_weeks_from_a_monday_to_the_end_of_this_week(now):
    start, stop = activity_window(now)
    assert (start, stop) == (datetime(2026, 9, 28, tzinfo=UTC), datetime(2026, 12, 21, tzinfo=UTC))
    assert start.weekday() == 0 and stop - start == timedelta(weeks=12)


def test_every_series_has_every_week_with_zero_where_nothing_happened():
    activity = weekly_activity({("reports", 0): 2, ("reports", 11): 1, ("expenses", 4): 3}, NOW).model_dump(mode="json")
    assert (
        activity["weeks"][0] == "2026-09-28" and activity["weeks"][-1] == "2026-12-14" and len(activity["weeks"]) == 12
    )
    series = {item["key"]: item for item in activity["series"]}
    assert series["reports"]["counts"] == [2] + [0] * 10 + [1] and series["reports"]["total"] == 3
    assert series["expenses"]["counts"][4] == 3 and series["tasks_created"]["counts"] == [0] * 12
    assert all(
        len(item["counts"]) == 12 and set(item) == {"key", "label", "counts", "total"} for item in series.values()
    )


def test_the_server_and_the_app_chart_the_same_series_under_the_same_names():
    model = (ROOT / "app" / "src" / "features" / "docs" / "docsModel.js").read_text(encoding="utf-8")
    block = re.search(r"export const ACTIVITY_SERIES = \[(.*?)\n\]", model, flags=re.S).group(1)
    assert re.findall(r"key: '(\w+)', label: '([^']+)'", block) == list(ACTIVITY_SERIES.items())
