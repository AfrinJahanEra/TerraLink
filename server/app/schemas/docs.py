"""The live /docs page: a pitch deck and the technical documentation in one public page (docs/DOCS_MODULE.md)."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Group = Literal["pitch", "technical"]
# open: anyone may read it. off: the admin switched it off. not_yet / ended: outside the scheduled window.
AccessState = Literal["open", "off", "not_yet", "ended"]
BODY_MAX = 40000


class DocsSettingsIn(BaseModel):
    enabled: bool
    visible_from: datetime | None = None
    visible_until: datetime | None = None


class DocsSettingsOut(DocsSettingsIn):
    state: AccessState
    updated_at: datetime


class SectionPublic(BaseModel):
    id: str
    title: str
    group: Group
    body: str


class SectionAdmin(SectionPublic):
    position: int
    visible: bool
    draft_body: str | None  # saved but not published; null when there is none
    has_draft: bool
    published_at: datetime | None
    updated_at: datetime


class SectionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    group: Group


class SectionPatch(BaseModel):
    """Only the fields that are sent change. The text goes to the draft; publishing is a separate step."""

    title: str | None = Field(default=None, min_length=1, max_length=120)
    visible: bool | None = None
    draft_body: str | None = Field(default=None, max_length=BODY_MAX)


class MoveIn(BaseModel):
    direction: Literal["up", "down"]


class TeamPublic(BaseModel):
    id: UUID
    name: str
    role: str
    email: str
    # Seconds since 1970 of the last change to the photo, or null when there is none. The page puts it in the photo's
    # address, so a replaced photo is fetched again instead of read from the browser's cache.
    photo_version: int | None


class TeamIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=200)


class TeamPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    role: str | None = Field(default=None, min_length=1, max_length=80)
    email: str | None = Field(default=None, min_length=3, max_length=200)


class Endpoint(BaseModel):
    method: str
    path: str
    summary: str
    access: Literal["public", "signed in", "admin"]


class EndpointGroup(BaseModel):
    tag: str
    endpoints: list[Endpoint]


class Feature(BaseModel):
    name: str
    status: Literal["live", "not_set_up"]
    detail: str


class ModelFile(BaseModel):
    # What the model is called: its folder when the file is just model.onnx (rfdetr_nano), else the file's own name.
    name: str
    file: str
    folder: str
    size_mb: float


class ActivitySeries(BaseModel):
    key: str
    label: str
    counts: list[int]  # one a week, in the order of Activity.weeks
    total: int


class Activity(BaseModel):
    """What happened a week at a time, as counts only. The page draws it as small column charts."""

    weeks: list[date]  # the Monday each week starts on, oldest first
    end: datetime
    series: list[ActivitySeries]


class LiveData(BaseModel):
    """What the running system says about itself, read when the page is opened. Nothing here is typed in by hand."""

    generated_at: datetime
    version: str
    stats: dict[str, int]
    activity: Activity
    features: list[Feature]
    models: list[ModelFile]
    api_total: int
    api_public: int
    api: list[EndpointGroup]


class DocsPublic(BaseModel):
    sections: list[SectionPublic]
    team: list[TeamPublic]
    live: LiveData
    settings: DocsSettingsOut


class DocsAdmin(BaseModel):
    settings: DocsSettingsOut
    sections: list[SectionAdmin]
    team: list[TeamPublic]
    live: LiveData
