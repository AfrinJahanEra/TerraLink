# The /docs page: pitch deck and technical documentation

`/docs` is a public page that holds two things in one place: a pitch deck (problem, solution, market, business model, traction, team, vision, and so on) and the technical documentation (architecture, API, data layer, AI layer, security, changelog, and so on). The administrator switches it on or off, schedules when it is visible, and edits every section from `/docs/edit`.

What makes it different from a static page: the numbers and lists that describe the running system are **read from the system each time the page opens**. The text around them is written by people and can be edited.

## What is live and what is written

| On the page | Where it comes from |
|---|---|
| Counts (water bodies, reports, verified reports, tasks, completed tasks, satellite comparisons and observations, waste scans, approved volunteers, documents) | One aggregate SQL query. Only counts: no names, emails or report text. |
| Feature matrix ("4 of 9 running") | Checked from this server's settings: a feature with no key or no model file says **Not set up**. |
| Installed models | The `.onnx` files found on disk, with their sizes. |
| API explorer (every endpoint, grouped, searchable) | The server's own OpenAPI document, so a new route appears without anyone editing the page. Each summary is the first paragraph of the route's description. When no server answers, the page shows `app/src/features/docs/apiList.json`, the same list saved from the code by `python -m scripts.export_api_list` (run it in `server/` after changing an endpoint; `tests/test_docs.py` fails until you do). |
| Team cards | The `docs_team` table (name, role, email, photo). |
| Everything else (problem, market, business model, vision, architecture text, and so on) | Sections stored in `docs_sections`. Editable. |

A section places a live block with a fenced code block: `` ```live:stats ``, `` ```live:features ``, `` ```live:models ``, `` ```live:api `` or `` ```live:team ``. In the editor, **How to write a section** lists everything the text supports.

## Visibility: on, off, and a schedule

One row in `docs_settings` decides who can open the page.

| State | When | What a visitor gets |
|---|---|---|
| `off` | The switch is off. This wins over dates. | `403` with code `docs_off` |
| `not_yet` | On, with a start in the future | `403` `docs_not_yet`, and the page shows when it opens |
| `ended` | On, with an end in the past (the end moment is exclusive) | `403` `docs_ended` |
| `open` | On, and now is inside the window (or no window is set) | the page |

The settings live in the database, so flipping the switch or changing the dates takes effect at once with no redeploy. The same rule covers the team photo route, so a closed page does not leak photos. Times are entered in the admin's own time zone and stored with a zone; the page shows them in Dhaka time. A window that closes before it opens is refused (`docs_window_order`), and a date without a time zone is refused (`docs_window_zone`).

## Editing

Open `/docs/edit` (the **Docs page** tab for the administrator). The permission is `docs.manage`, held by the administrator only (`server/app/core/permissions.py`, mirrored in `app/src/domain/access.js`).

- **Draft and publish.** Saving a section writes `draft_body`; the public page keeps showing the published `body` until you press **Publish**. **Discard draft** goes back to what is published.
- **Order and visibility.** Move a section up or down inside its group (pitch or technical), or hide it. Hidden and never-published sections are not served.
- **Add or delete a section.** The id is made from the title (`/docs#market`). The `team` section cannot be deleted (`section_required`).
- **Team.** Add people with a name, role, email and an optional photo. Any photo shape works: the server crops it to a square 320 × 320 JPEG centred slightly above the middle (faces are usually in the top half), strips its metadata (EXIF, GPS) and stores it in the database. A person without a photo gets an initials avatar on the same square.
- **Preview** shows the section as visitors will see it.

The editor needs the TerraLink server. Without one (the demo build) the page shows the copy that ships with the app and a note.

## Endpoints

Public, rate-limited per IP:

| Method and path | Returns |
|---|---|
| `GET /api/v1/public/docs` | published sections, team, live data |
| `GET /api/v1/public/docs/team/{id}/photo` | the 320 × 320 JPEG (cached for an hour; the URL carries `?v=` so a new photo shows at once) |

Administrator only (`docs.manage`):

| Method and path | Does |
|---|---|
| `GET /api/v1/admin/docs` | settings, all sections with drafts, team |
| `PUT /api/v1/admin/docs/settings` | switch, `visible_from`, `visible_until` |
| `POST /admin/docs/sections`, `PATCH`, `DELETE /admin/docs/sections/{id}` | create, edit (draft), delete |
| `POST /admin/docs/sections/{id}/publish`, `/discard`, `/move` | publish, drop the draft, reorder |
| `POST /admin/docs/team`, `PATCH`, `DELETE /admin/docs/team/{id}`, `POST /admin/docs/team/{id}/photo` | team |

## Export and sharing

The **Export** menu on the page offers:

- **Download as Markdown**: every section, with the live blocks written out as real tables and the diagrams as text, so the file stands on its own.
- **Save as PDF (print)**: the browser's print dialog with a print layout (no header or sidebar). Choose "Save as PDF".
- **Copy link**: the address of the page. Each section also has its own anchor (`/docs#market`) with a copy button.

## The text that ships with the app

When the database has no sections yet, the first request fills it from `server/app/services/docs_defaults.json`. The same content is bundled in the app as `app/src/features/docs/defaultDocs.json` for the demo build and as the "offline" fallback. **The two files must stay identical** (a test checks it). They are generated from the team's pitch deck, report and README, and the model facts from `ml/models.json`.

**New text reaches a database that already has the old one.** Each section in the defaults may list `replaces`: the fingerprints (the first 16 hex characters of the SHA-256 of `title + "\n" + body`) of the text earlier versions shipped. Once after each server start, a section whose stored title and text are exactly one of those, and which has no draft, gets the new text. A section an administrator has edited, renamed or has a draft on is never touched, and the update itself checks the old text again, so an edit made at the same moment wins. To ship new text for a section, add the fingerprint of its current shipped text to `replaces` and change the body, in both files.

Version 2 of the defaults follows the pitch deck (`docs/Terralink_Pitch_v18.pptx`) and the report (`docs/TerraLink_MagoByte.docx`): the problem and the district figures, the market and cost tables, milestones, the ask and what it pays for, the SDGs, and the challenges solved and still open.

**Special blocks**, besides the older ```` ```diagram ```` (rows of boxes) and the ```` ```live:… ```` blocks:

- ```` ```flow ````: a process drawn like the pitch deck's "How it works" slide, in a Mermaid-like text: `columns A | B | C` for the numbered steps, `lane Name` for each row (who does it), `2 id[Title (detail)]` for a box at step 2 (`[..]` a main step, `{..}` a decision, `[[..]]` done by TerraLink, `([..])` a side path), and `a --> b`, `a -.-> b` (dashed) or `a -->|Yes| b` for the arrows. Arrows run in the gaps between lanes, never through a box, and a legend appears when a diagram has decisions or side paths. The solution, go-to-market, architecture and data flow sections use it.
- ```` ```figures ````: big numbers, one `value | what it is` a line.
- ```` ```bars ````: a one-colour bar chart, one `label | value` a line; the bar's length comes from the first number in the value, and a first line starting with `#` is the chart's title.
- A list where every item starts with **bold** text is drawn as cards (numbered for `1.` lists), and a quote that starts with `**Label:**` as a highlighted box.

The Markdown export writes figures and bar charts as tables.

The market figures (TAM, SAM, SOM), the prices, the forecast and the ask in those defaults come from the team's own pitch deck and are the team's estimates. Read them before you show the page to a judge or investor, and edit them in `/docs/edit` if anything has moved.

## Limits, said plainly

- There is no version history: publishing replaces the text. Keep a copy elsewhere if you need one.
- The editor is a Markdown text box with a preview, not a WYSIWYG editor.
- Until an administrator adds the team in `/docs/edit`, the Team section shows the four people from the defaults (name and role: Md. Mahbub Ur Rahman, Naybur Rahman Sinha, Afrin Jahan Era, Redwan Ahmed Nirob) with no emails and no photos. No contact details are invented. Once anyone is added there, only the people added there are shown, so add all four.
- If every section is deleted, the defaults come back on the next read.
- A hidden or draft-only section is not served, but anything an administrator publishes is public: do not put private information in a section.
- Live counts include the sample records a demo workspace is seeded with. On a real deployment they are the real counts.

## Tests

- `server/tests/test_docs.py`: the access rule, slugs, defaults (including the figures and bars blocks), which shipped text is replaced, photo cropping, model file discovery. No database.
- `server/tests/db/test_docs_api.py`: the whole flow against a real Postgres (switch, schedule, drafts, order, team photos, permissions, validation, and new shipped text reaching untouched sections only).
- `app/src/features/docs/__tests__/docs.test.js`: the Markdown, diagram, flow (including that no arrow crosses a box), figures and bars parsers, search, date handling and export.
