"""The live /docs page (docs/DOCS_MODULE.md): who may read it and when, what the admin can change, and the numbers on it.

The page has two halves. The written half (sections and team) is edited by the admin. The live half is read from the running
system whenever the page is opened (counts, the models on disk, the endpoints the API really serves), so it cannot drift from
what the product is."""

import hashlib
import io
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import asyncpg
from fastapi import FastAPI
from PIL import Image, ImageOps

from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.repositories.docs import DocsRepository
from app.schemas.docs import (
    Activity,
    ActivitySeries,
    DocsAdmin,
    DocsPublic,
    DocsSettingsIn,
    DocsSettingsOut,
    EndpointGroup,
    Feature,
    LiveData,
    ModelFile,
    SectionAdmin,
    SectionCreate,
    SectionPatch,
    SectionPublic,
    TeamIn,
    TeamPatch,
    TeamPublic,
)
from app.schemas.team import Member
from app.services.images import prepare

DEFAULTS_FILE = Path(__file__).with_name("docs_defaults.json")
PHOTO_EDGE = 320  # every team photo is cut to a square this big, so the cards look alike
PHOTO_QUALITY = 85
REQUIRED_SECTION = (
    "team"  # the pitch deck must have a Team section (the evaluation asks for it), so it cannot be deleted
)
ACTIVITY_WEEKS = 12
# The same series, names and order as ACTIVITY_SERIES in app/src/features/docs/docsModel.js (tests/test_docs.py compares them).
ACTIVITY_SERIES = {
    "reports": "Reports sent",
    "tasks_created": "Tasks created",
    "tasks_completed": "Tasks completed",
    "expenses": "Costs recorded",
}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MESSAGES = {
    "off": "The documentation page is not available right now.",
    "not_yet": "The documentation page is not open yet.",
    "ended": "The documentation page is closed.",
}


def access_state(enabled: bool, visible_from: datetime | None, visible_until: datetime | None, now: datetime) -> str:
    """open, off, not_yet or ended. Off wins over the dates. The end is exclusive: at that moment the page is closed."""
    if not enabled:
        return "off"
    if visible_from is not None and now < visible_from:
        return "not_yet"
    if visible_until is not None and now >= visible_until:
        return "ended"
    return "open"


def slug(title: str, taken: set[str]) -> str:
    """A section's address from its title: 'Go-to-market plan' becomes 'go-to-market-plan'. Never one that exists."""
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:36].strip("-")
    if not base or not base[0].isalpha():
        base = f"section-{base}".strip("-")
    candidate, number = base, 2
    while candidate in taken:
        candidate = f"{base}-{number}"
        number += 1
    return candidate


def load_defaults() -> dict:
    return json.loads(DEFAULTS_FILE.read_text(encoding="utf-8"))


def text_fingerprint(title: str, body: str) -> str:
    """A short fingerprint of a section's title and text. docs_defaults.json lists, under `replaces`, the fingerprints of
    the earlier default texts of each section, so a stored copy of one of them can be recognised."""
    return hashlib.sha256(f"{title}\n{body}".encode()).hexdigest()[:16]


def outdated_defaults(rows, content: dict) -> list[tuple[str, str, str, str, str]]:
    """The stored sections that still hold an earlier default text word for word, with no draft: nobody has edited them, so
    they move to the current default. Returns (id, new title, new body, old title, old body). An edited section never
    matches a fingerprint, so it is never touched."""
    current = {item["id"]: item for item in content["sections"]}
    out = []
    for row in rows:
        item = current.get(row["id"])
        if item is None or row["draft_body"] is not None:
            continue
        if (row["title"], row["body"]) == (item["title"], item["body"]):
            continue
        if text_fingerprint(row["title"], row["body"]) in item.get("replaces", ()):
            out.append((row["id"], item["title"], item["body"], row["title"], row["body"]))
    return out


def team_photo(raw: bytes) -> bytes:
    """The stored copy of a team photo: checked, turned upright, cut to a 320 px square around the upper middle (where
    faces are), and re-encoded as a JPEG without metadata."""
    prepared = prepare(raw)  # refuses what is not a real JPEG, PNG or WebP, and anything too big; drops EXIF
    square = ImageOps.fit(prepared.image, (PHOTO_EDGE, PHOTO_EDGE), Image.LANCZOS, centering=(0.5, 0.35))
    out = io.BytesIO()
    square.save(out, "JPEG", quality=PHOTO_QUALITY, optimize=True)
    return out.getvalue()


def _endpoint_access(path: str) -> str:
    if path.startswith("/api/v1/public") or path in ("/health", "/ready"):
        return "public"
    return "admin" if "/admin/" in path else "signed in"


def _first_paragraph(text: str, limit: int = 160) -> str:
    """An endpoint's description up to its first blank line, as one line: a sentence that wraps in the code stays whole.
    Past `limit` characters it is cut at a word and ends in an ellipsis."""
    words = " ".join(text.split("\n\n")[0].split())
    return words if len(words) <= limit else words[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def api_groups(app: FastAPI) -> tuple[list[EndpointGroup], int, int]:
    """Every endpoint the API serves, read from its own OpenAPI description, grouped by tag. Returns the groups, the total
    and how many need no sign-in. Access is told from the path alone: /public and the health checks are open, /admin is the
    admin's, the rest needs a sign-in."""
    try:
        spec = app.openapi()
    except Exception:  # a broken schema must not take the whole page down
        return [], 0, 0
    groups: dict[str, list] = {}
    total = public = 0
    for path, methods in sorted(spec.get("paths", {}).items()):
        for method, operation in methods.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            text = (operation.get("description") or operation.get("summary") or "").strip()
            access = _endpoint_access(path)
            tag = (operation.get("tags") or ["other"])[0]
            groups.setdefault(tag, []).append(
                {"method": method.upper(), "path": path, "summary": _first_paragraph(text), "access": access}
            )
            total += 1
            public += access == "public"
    return [EndpointGroup(tag=tag, endpoints=endpoints) for tag, endpoints in sorted(groups.items())], total, public


def model_files(model_dir: Path) -> list[ModelFile]:
    """The ONNX models installed on this server, found on disk. Their names and sizes are facts, not text someone typed."""
    try:
        files = sorted(model_dir.rglob("*.onnx"))
    except OSError:
        return []
    found = []
    for file in files:
        # models/waste-detection/rfdetr_nano/model.onnx is the model "rfdetr_nano", in the folder "waste-detection".
        named_by_folder = file.stem == "model" and file.parent != model_dir
        found.append(
            ModelFile(
                name=file.parent.name if named_by_folder else file.stem,
                file=file.name,
                folder=file.parent.parent.name
                if named_by_folder and file.parent.parent != model_dir
                else file.parent.name,
                size_mb=round(file.stat().st_size / 1_000_000, 1),
            )
        )
    return found


def activity_window(now: datetime, weeks: int = ACTIVITY_WEEKS) -> tuple[datetime, datetime]:
    """From the first Monday (00:00 UTC) of the `weeks` weeks that end with this one, to the Monday after it."""
    today = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    monday = today - timedelta(days=today.weekday())
    return monday - timedelta(weeks=weeks - 1), monday + timedelta(weeks=1)


def weekly_activity(counts: dict[tuple[str, int], int], now: datetime, weeks: int = ACTIVITY_WEEKS) -> Activity:
    """The charts' data from the counts the database returned: every series, every week, zero where nothing happened."""
    start, _ = activity_window(now, weeks)
    series = []
    for key, label in ACTIVITY_SERIES.items():
        row = [counts.get((key, week), 0) for week in range(weeks)]
        series.append(ActivitySeries(key=key, label=label, counts=row, total=sum(row)))
    return Activity(weeks=[(start + timedelta(weeks=week)).date() for week in range(weeks)], end=now, series=series)


class DocsService:
    def __init__(self, pool: asyncpg.Pool, app: FastAPI, now: datetime | None = None):
        self.repo = DocsRepository(pool)
        self.app = app
        self._now = now

    def now(self) -> datetime:
        return self._now or datetime.now(UTC)

    # --- reading -----------------------------------------------------------------------------------------------------

    async def _ensure_defaults(self) -> None:
        """The first time the page is opened (or after the sections were all deleted) it starts from the written defaults.
        After that, once per server start, sections still holding an older default text move to the current one."""
        if await self.repo.section_count():
            await self._refresh_defaults()
            return
        content = load_defaults()
        counters: dict[str, int] = {}
        rows = []
        for item in content["sections"]:
            position = counters.get(item["group"], 0)
            counters[item["group"]] = position + 1
            rows.append((item["id"], item["title"], item["group"], position, item["body"]))
        await self.repo.insert_defaults(rows)

    async def _refresh_defaults(self) -> None:
        """A new release can improve the default text. A section nobody edited (its text is still exactly an earlier default)
        gets the new text; anything an admin changed stays as they left it. Checked once per server start."""
        state = getattr(self.app, "state", None)
        if state is not None and getattr(state, "docs_defaults_checked", False):
            return
        updates = outdated_defaults(await self.repo.section_texts(), load_defaults())
        if updates:
            await self.repo.refresh_defaults(updates)
        if state is not None:
            state.docs_defaults_checked = True

    def _settings_out(self, row) -> DocsSettingsOut:
        state = access_state(row["enabled"], row["visible_from"], row["visible_until"], self.now())
        return DocsSettingsOut(
            enabled=row["enabled"], visible_from=row["visible_from"], visible_until=row["visible_until"],
            state=state, updated_at=row["updated_at"],
        )  # fmt: skip

    async def live(self) -> LiveData:
        from app.main import API_VERSION  # imported here: app.main imports the routers, which import this module

        state = self.app.state
        settings = state.settings
        now = self.now()
        stats = await self.repo.stats()
        activity = weekly_activity(await self.repo.activity(*activity_window(now)), now)
        models = model_files(settings.model_dir)
        groups, total, public = api_groups(self.app)
        sat_model = any(model.name == settings.sat_waste_model for model in models)
        features = [
            Feature(name="Database and sign-in", status="live", detail="PostgreSQL with PostGIS; Supabase Auth"),
            Feature(
                name="Waste detection on phone photos",
                status="live" if state.detector is not None else "not_set_up",
                detail="RF-DETR Nano on ONNX Runtime",
            ),
            Feature(
                name="Satellite waste segmentation",
                status="live" if sat_model else "not_set_up",
                detail=f"{settings.sat_waste_model} on ONNX Runtime",
            ),
            Feature(name="Satellite water measurement", status="live", detail="Sentinel-2 NDWI from Earth Search"),
            Feature(
                name="Dynamic World cross-check",
                status="live" if settings.gee_project else "not_set_up",
                detail="Google Earth Engine, a second opinion on water area",
            ),
            Feature(
                name="Copilot answers from the database",
                status="live" if settings.gemini_api_key else "not_set_up",
                detail="Gemini text-to-SQL behind a read-only guard",
            ),
            Feature(
                name="Document search",
                status="live" if state.embedder is not None else "not_set_up",
                detail="Public PDFs, cited by page",
            ),
            Feature(
                name="Vision check second opinion",
                status="live" if state.vision_verifier is not None else "not_set_up",
                detail="OpenRouter, only when the detector finds nothing",
            ),
            Feature(
                name="Email and calendar invitations",
                status="live" if settings.smtp_user and settings.smtp_pass else "not_set_up",
                detail="SMTP from the worker",
            ),
        ]
        return LiveData(
            generated_at=now, version=API_VERSION, stats=stats, activity=activity, features=features, models=models,
            api_total=total, api_public=public, api=groups,
        )  # fmt: skip

    def _team(self, rows) -> list[TeamPublic]:
        return [TeamPublic(**row) for row in rows]

    async def public(self) -> DocsPublic:
        """The page for everyone. Refused with the reason when it is off or outside its window."""
        await self._ensure_defaults()
        settings = self._settings_out(await self.repo.settings())
        if settings.state != "open":
            raise Forbidden(
                MESSAGES[settings.state],
                code=f"docs_{settings.state}",
                details={  # plain strings: the error body is JSON
                    "opens_at": settings.visible_from.isoformat() if settings.visible_from else None,
                    "closes_at": settings.visible_until.isoformat() if settings.visible_until else None,
                },
            )
        sections = [SectionPublic(**row) for row in await self.repo.sections(published_only=True)]
        return DocsPublic(
            sections=sections, team=self._team(await self.repo.team()), live=await self.live(), settings=settings
        )

    async def admin(self) -> DocsAdmin:
        """Everything, whether or not the page is open: drafts, hidden sections, the settings and the state they give."""
        await self._ensure_defaults()
        settings = self._settings_out(await self.repo.settings())
        sections = [SectionAdmin(**row) for row in await self.repo.sections(published_only=False)]
        return DocsAdmin(
            settings=settings, sections=sections, team=self._team(await self.repo.team()), live=await self.live()
        )

    async def photo(self, member_id: UUID) -> bytes:
        """A team photo, only while the page itself is open to the public."""
        settings = self._settings_out(await self.repo.settings())
        if settings.state != "open":
            raise Forbidden(MESSAGES[settings.state], code=f"docs_{settings.state}")
        data = await self.repo.photo(member_id)
        if not data:
            raise NotFound("That person has no photo.", code="photo_not_found")
        return bytes(data)

    # --- the admin's changes -----------------------------------------------------------------------------------------

    async def save_settings(self, member: Member, body: DocsSettingsIn) -> DocsSettingsOut:
        for value in (body.visible_from, body.visible_until):
            if value is not None and value.tzinfo is None:
                raise Invalid("Give the date and time with a time zone.", code="docs_window_zone")
        if body.visible_from and body.visible_until and body.visible_until <= body.visible_from:
            raise Invalid("The page must close after it opens.", code="docs_window_order")
        row = await self.repo.save_settings(member.id, body.enabled, body.visible_from, body.visible_until)
        return self._settings_out(row)

    async def _section(self, section_id: str):
        await self._ensure_defaults()  # an edit may be the very first call, before anyone has opened the page
        row = await self.repo.section(section_id)
        if row is None:
            raise NotFound("There is no such section.", code="section_not_found")
        return row

    async def create_section(self, member: Member, body: SectionCreate) -> SectionAdmin:
        if not body.title.strip():
            raise Invalid("A section needs a title.", code="section_title")
        await self._ensure_defaults()
        taken = {row["id"] for row in await self.repo.sections(published_only=False)}
        ids = await self.repo.group_ids(body.group)
        row = await self.repo.insert_section(
            member.id, slug(body.title, taken), body.title.strip(), body.group, len(ids)
        )
        return SectionAdmin(**row)

    async def patch_section(self, member: Member, section_id: str, body: SectionPatch) -> SectionAdmin:
        await self._section(section_id)
        title = body.title.strip() if body.title is not None else None
        if title is not None and not title:
            raise Invalid("A section needs a title.", code="section_title")
        row = await self.repo.patch_section(member.id, section_id, title, body.visible, body.draft_body)
        return SectionAdmin(**row)

    async def publish_section(self, member: Member, section_id: str) -> SectionAdmin:
        await self._section(section_id)
        return SectionAdmin(**await self.repo.publish_section(member.id, section_id))

    async def discard_draft(self, member: Member, section_id: str) -> SectionAdmin:
        await self._section(section_id)
        return SectionAdmin(**await self.repo.discard_draft(member.id, section_id))

    async def move_section(self, section_id: str, direction: str) -> list[SectionAdmin]:
        """Swaps a section with its neighbour in the same group. At the end of the group nothing moves."""
        section = await self._section(section_id)
        ids = await self.repo.group_ids(section["group"])
        index = ids.index(section_id)
        other = index - 1 if direction == "up" else index + 1
        if 0 <= other < len(ids):
            ids[index], ids[other] = ids[other], ids[index]
            await self.repo.set_positions(ids)
        return [SectionAdmin(**row) for row in await self.repo.sections(published_only=False)]

    async def delete_section(self, section_id: str) -> None:
        await self._section(section_id)
        if section_id == REQUIRED_SECTION:
            raise Conflict(
                "The Team section is required, so it cannot be deleted. Hide it instead.", code="section_required"
            )
        await self.repo.delete_section(section_id)

    # --- the team ----------------------------------------------------------------------------------------------------

    @staticmethod
    def _clean_email(value: str) -> str:
        email = value.strip()
        if not EMAIL.match(email):
            raise Invalid("Enter a valid email address.", code="team_email")
        return email

    async def add_team(self, member: Member, body: TeamIn) -> TeamPublic:
        name, role = body.name.strip(), body.role.strip()
        if not name or not role:
            raise Invalid("The name and role cannot be empty.", code="team_blank")
        return TeamPublic(**await self.repo.insert_team(member.id, name, role, self._clean_email(body.email)))

    async def patch_team(self, member: Member, team_id: UUID, body: TeamPatch) -> TeamPublic:
        if await self.repo.team_member(team_id) is None:
            raise NotFound("There is no such team member.", code="team_not_found")
        email = self._clean_email(body.email) if body.email is not None else None
        name = body.name.strip() if body.name is not None else None
        role = body.role.strip() if body.role is not None else None
        if "" in (name, role):
            raise Invalid("The name and role cannot be empty.", code="team_blank")
        return TeamPublic(**await self.repo.patch_team(member.id, team_id, name, role, email))

    async def set_team_photo(self, member: Member, team_id: UUID, raw: bytes) -> TeamPublic:
        if await self.repo.team_member(team_id) is None:
            raise NotFound("There is no such team member.", code="team_not_found")
        return TeamPublic(**await self.repo.set_photo(member.id, team_id, team_photo(raw)))

    async def delete_team(self, team_id: UUID) -> None:
        if not await self.repo.delete_team(team_id):
            raise NotFound("There is no such team member.", code="team_not_found")
