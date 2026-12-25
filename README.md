# TerraLink

**A wetland monitoring and response workspace for NGO project teams and communities in Bangladesh.**

TerraLink turns a possible change in a wetland, seen from satellite imagery or reported by a resident with a photo, into a documented, accountable and costed field response. Review, task assignment, scheduling, expenses, communication and reporting all happen in one ERP-style workspace instead of across spreadsheets, chat groups and email threads.

| | |
|---|---|
| **Live demo** | [https://terralink-probah.vercel.app](https://terralink-probah.vercel.app) |
| **Project type** | A React web app with a FastAPI + Supabase backend. Without the backend it runs as a browser-only demo with sample data |
| **Status** | Working system. The live demo link is the browser-only demo with sample monitoring data; the backend is run separately (`server/docs/DEPLOY.md`) |


---

## 1. Problem Statement

Wetlands such as ponds, beels, haors and lakes are central to flood control, fisheries, groundwater recharge and livelihoods in Bangladesh. Around fast-growing areas such as Dhaka, Gazipur, Savar and Narayanganj they are under steady pressure from land filling, encroachment, construction and seasonal degradation.

NGOs and community programmes that protect these sites face a practical operational gap rather than a lack of concern.

| Challenge | What happens today |
|---|---|
| **Detection is disconnected from action** | Satellite imagery can show that visible water area has changed, but there is no structured step that turns that signal into a reviewed decision and a field assignment. |
| **Evidence is scattered** | Observations, photos and field notes live in personal phones, chat groups and separate folders. Decisions are rarely recorded with a reason. |
| **Accountability is unclear** | It is often unclear who was asked to verify a site, by when, and whether the work was completed. |
| **Costs are not linked to work** | Field expenses are tracked in spreadsheets that are not connected to the task, the site or the programme budget, so overspending is noticed late. |
| **Coordination is manual** | Meetings, deadlines and reminders are arranged one message at a time, with no shared schedule or communication record. |
| **Reporting is slow** | Donor and programme reports are assembled by hand from many sources, which is time-consuming and hard to verify. |
| **Language barrier** | Many field staff are more comfortable asking questions in Bangla than navigating English dashboards. |

The result is that a possible wetland loss may be noticed but not verified, verified but not documented, or acted on without a clear record of cost and responsibility.

## 2. Our Solution

TerraLink is a single operational workspace that connects the full chain of work:

**Observe → Review → Decide → Assign → Schedule → Verify → Record cost → Communicate → Report**

Core ideas:

- **A change is a prompt for human review, not proof.** Every satellite observation goes to a review queue where a manager records a documented decision (Confirmed for follow-up, Inconclusive, or No change) with a written reason.
- **Every decision becomes accountable work.** Confirmed findings become field tasks with an assignee, priority, due date, estimated cost and activity history.
- **Costs stay linked.** Each expense is tied to a task and a site, and rolls up into site budgets and programme totals. Over-budget situations are flagged straight away.
- **Integrations sit where the work happens.** Calendar events and email are actions inside tasks, meetings, budgets and reports. There is no separate integrations or settings page.
- **Residents can report what they see, without an account.** Anyone can send a photo report for a real water body and follow every report's status under Explore. Name and contact are optional. Reports start as Pending and a manager verifies or rejects each one with a recorded reason. Only staff (managers and field coordinators) sign in.
- **Real outlines on real imagery.** Water bodies are drawn from their OpenStreetMap shorelines on satellite imagery, and a manager can add any lake, pond or wetland in Bangladesh from the map.
- **Measured change, not invented change.** Pick a water body and two dates. TerraLink finds real Sentinel-2 scenes, measures the water inside the outline on each date, and reports the difference with its uncertainty, or says plainly that the data does not support a measurement.
- **Verified outcome.** A verified report becomes an assigned task with a deadline, costs that need approval, completion photos, and a manager's decision on whether the problem was resolved.
- **AI-checked photo evidence.** Report photos are scanned for waste when they are added, and a vision model compares the problem photo with the after-photos before a manager closes a task (section 8).
- **Notifications that reach people.** Assigning a task emails the coordinator with a calendar invitation, and a manager can start a Google Meet from a task (section 11).
- **Assistance in English, Bangla and Banglish.** TerraLink Copilot answers operational questions, such as which tasks are pending or overdue, using only the records the signed-in role may see (section 10).
- **Reports from live state.** A report is generated from the current workspace, including evidence, decisions, tasks, cost variance, limitations and sources. It downloads as a PDF or is emailed to chosen people with the PDF attached.

## 3. Who It Is For

| Who | Need |
|---|---|
| **Project managers** at environmental NGOs | Review findings, assign and approve work, control budgets, brief stakeholders. They never do the field work they approve |
| **Field coordinators** | See only their own tasks and a map of the lakes they need to go to, with directions; start work, submit completion photos, record field costs |
| **Programme leads and donors** | Receive clear, sourced and honest progress reports |
| **Residents and community members** (no account) | Report a problem with a photo and a map pin, and explore every report and where it stands, their own marked Yours |

## 4. End-to-End Workflow

```
 Satellite comparison          Manager review             Field operations
 ────────────────────          ──────────────             ────────────────
 Site flagged as          ──►  Review queue        ──►    Task created and assigned
 "Needs review"                Site review                 Field visit scheduled
                               Documented decision        Calendar / email
                                                                 │
                                                                 ▼
 Reporting                     Finance                    Verification
 ─────────                     ───────                    ────────────
 A4 report generated     ◄──   Expenses linked to   ◄──   Evidence, notes and
 Shared by email               task and site budget       status updates
 Briefing scheduled            Over-budget warning
```

1. A monitored site is marked **Needs review**, or a resident sends a photo report that a manager checks and verifies.
2. The manager opens the **Site review** page, compares the annual satellite composites, and records a decision with a reason.
3. A **field verification task** is created and assigned. A field visit is scheduled and the assignee is notified.
4. The field coordinator updates progress, adds notes and evidence, and records **actual costs**.
5. Approved requests go on the lake's receipt and into the **total expense**. When a lake's budget runs out, approving a request adds the missing money to it.
6. The manager generates a **report**, shares it by email, and schedules a briefing if needed.
7. Each task and meeting keeps its own history of emails and calendar events.

## 5. Modules

The navigation is organised like an ERP, with each area of work in its own module.

### Navigation

There is no dashboard and no sidebar. A top bar holds the tabs in the middle, in the order they are used: **Reports**, **Tasks**, **Budget**, **Sites** and **Team**, then **Atlas** (the water atlas), which every role has. The open tab has a pale rounded square behind it, and the tabs sit well apart. They carry no numbers. A role sees only its tabs: a coordinator sees **Tasks**, **Map** and **Atlas**, and the admin **Team** and **Atlas**. Map shows where they are (a blue dot) and the lakes where they have open work, nearest first, each with its distance and **Directions**, which opens Google Maps with the route from their location. Nothing else is shown there: no status, reports or budgets. What is waiting comes from the **bell** beside the profile. Its red number counts what arrived since the list was last opened, and opening it clears the number. The list groups everything still waiting (for the manager: reports to review, work to approve, money requests, late tasks and lakes to decide; for a coordinator: tasks sent back, late or due today). New items have a dot, each group shows three with **View all**, and each item opens the report, task, lake or budget it is about. On tablets the tabs move to a second row under the logo. On phones they move to a bar along the bottom of the screen, each tab an icon with a short label, and the Ask AI button sits just above it.

The Reports tab handles a report without leaving the list. The list fills the page until a report is clicked; the report then opens beside the list on wide screens, or slides in from the right on smaller ones, and × or Esc closes it. It shows a large photo at the top (the report's own, or else a credited photo of the lake, labelled as not from the report), the details and, folded away, the review history. Below them, **View satellite comparison** opens the lake's full satellite comparison as a floating page over the list: the before and after images on the left; the dates, the result with **Save to site record**, and **Summary**, **Water area** and **Data quality** tabs on the right; and the site PDF. Closing it returns to the report. Under that button is the review: a note, then **Verify and assign task** (task, field coordinator, deadline and budget, all required) or **Reject** with a reason. A verified report can be given another task, and a rejected one can be reopened. The **Sites** tab is one list of the lakes: name, status, open reports, open tasks, budget used and next visit, with status filters, **Add site** and **Export CSV**. A row opens the lake's review and satellite comparison pages. On phones each row shows the numbers as one short line. `/map` is the coordinator's map; the manager's map is on the public side (`/explore`).

**Ask AI** (TerraLink Copilot) is a round button in the bottom-right corner of every workspace page. It opens a chat panel (full screen on phones) with three suggested questions, and the conversation stays while moving between pages. The account menu, opened from the avatar, holds **Report & settings** and **Sign out**. Report & settings opens one floating page over the current page (`?sheet=report` or `?sheet=settings`, so it works on any workspace page). It has two capsule tabs. **Progress report** is the manager's report (see Reports below). **Settings** is a staff card (name, email, role), what the role can and cannot do, and, for the manager, **Reset** for the sample data with a confirm step. A coordinator gets Settings only. The old `/reports` address opens the report over the Reports tab. The project manager starts on Reports; a coordinator starts on **My tasks**, with their next meeting above the board.

### Monitoring

| Module | Description |
|---|---|
| **Sites list** | One row per lake: location, mapped area, status, open community reports, open tasks, budget used and the next visit. Manager only. |
| **Community reports** | Review queue for photo reports from residents. Each report shows its photos, location, dates and review history, and a manager can start review, verify, or reject with a reason, then create a field task from a verified report. Each report also shows the AI waste detection: marked photos, severity and a PDF. |
| **Satellite comparison** | Choose a water body and two dates. TerraLink picks the clearest Sentinel-2 scene near each date, draws both over the same extent with a swipe or side-by-side view, shows the water mask and mapped outline, and reports measured water area per date, the change, a verdict and the data quality. A manager or operator can save the result to the site record. |
| **Site review** | The saved measurement (or an honest "not yet measured"), the observation record and the manager decision panel. |
| **Review queue** | Observations awaiting a documented decision, sites with data-quality gaps (for example heavy cloud cover), and the register of recorded decisions. |

### Field Operations

| Module | Description |
|---|---|
| **Tasks** | One list of assigned work under capsule filters: **To approve**, **Active**, **Overdue** and **Done** for the manager; **To do**, **Submitted** and **Done** for a field coordinator. The page opens on the first filter with something in it. Each row shows the task, its ID and lake, its stage when that is Blocked or In progress (with the reason when blocked), the person, the deadline ("2 days overdue" in red, "Due in 3 days") and the budget. Late work comes first, then by deadline; one search box finds a task by title, ID, lake or person, and a lake's page opens the list filtered to that lake. A task can come from a verified community report and keeps the link. Stages: Open, In progress, Blocked (reason required), Awaiting verification, Completed and Cancelled (reason required); overdue is a flag, not a stage. A task opens in a side panel with no step-by-step instructions. Under the description, a four-step bar (Open, In progress, Awaiting verification, Completed) shows at a glance where the task is, with "blocked" added to In progress when it is blocked. Below it is only what can happen next: one row of buttons (Start work, Mark as done, Report blocked or Resume work for the coordinator; Send reminder, Set up meeting and Cancel task for the manager), then the report photo beside the photos of the finished work, the review (Check photos with AI, the result, a note, Approve or Send back), the costs as one "spent of budget" line with each expense, the plan (person, deadline, budget), notes, and the history folded away. The completion review includes the AI cleanup check (section 8.2). |
| **Schedule and meetings** | Month calendar and agenda views of meetings and task deadlines. Supports field visits, review meetings, report briefings, budget reviews and team syncs, with attendees, agenda, calendar sync and invitations. |
| **Meetings** | One dialog, opened from **Meeting** on the Team page, **Set up meeting** in a task, a lake's page or a report. Tap team members to invite them (field team and office in two groups; a task's coordinator comes already picked), or type any other email. Then title, date, start, length and an optional agenda. **Create meeting** makes a Google Meet link from the manager's Google account: the meeting goes into the manager's Google Calendar and each guest's, and each guest is emailed the link. The dialog then shows the link with Copy, who was invited, and **Join now**. |

### Finance

| Module | Description |
|---|---|
| **Budgets** | Built around one flow: each lake has a budget; when the field team needs money they send a request; the project manager approves or rejects it; an approved request goes on the lake's receipt and into the total expense. The page has three parts. **Total expense** at the top, with the total budget and what is left. **Requests**, one ticket each: the amount on the stub, then what it is for, the lake, who asked and what the lake will have left (or how much its budget is short), with **Approve** and **Reject** (a reason is needed). When the lake's budget cannot cover a request, the button reads **Approve + ৳X budget** and approving it also raises the lake's budget by that amount. **Lakes**, one paper receipt each: the budget (with **Edit**, and any money added on approval), every approved payment with its date and amount, then Spent and Left. A payment with a receipt photo opens it. |
| **Expenses** | Ledger of costs by category with an optional receipt photo. An expense counts toward the task and site cost only after the project manager approves it; a rejected one needs a reason. |

### People

| Module | Description |
|---|---|
| **Team** | **Field team**: one card per field coordinator. At the top: initials, name, availability (Available, Limited or On leave) and the number of late tasks. Then **Workload**, open tasks against their limit (**Max open tasks**, e.g. 3/4), with "Can take 1 more", "Full" or "1 over limit" and a bar with one segment per task they can hold: teal for a task, amber above the limit, grey while free. Under it, their open tasks, soonest first, each with its lake and due date ("Tomorrow", "11 Dec", or "2d late" in red; blocked tasks say so); three show, the rest behind "N more", and a task opens it. **Assign task** opens the new-task form with that person already chosen (not shown for someone on leave). **Office**: everyone else as plain rows with role, email and availability. **Meeting** opens the meeting dialog; **Add member** and **Edit** open one short form (name, email, role, availability, and max open tasks for field coordinators). |

### Reporting

| Module | Description |
|---|---|
| **Reports** | Opens from the account menu (**Report & settings**) as a floating page over the current page. Generates a report for a chosen site and date range: key figures, water bodies, decisions, community reports, tasks, cost variance, limitations and sources. **Download PDF** saves it to the device. **Send** opens a list of people (team members plus any extra address); each person has their own Send button, and the email carries a subject, a summary table and the PDF as an attachment. A report briefing can also be scheduled. |
| **TerraLink Copilot** | Free-text questions in English, Bangla or Banglish, answered from the current workspace state within the role's access, with source chips that show which records were used (section 10). When information is not available it says so instead of guessing. |

### Volunteers

People who want to work for the lakes sign up at `/volunteer/signup` (and come back through **Volunteer login**), fill a form (where they live, which lakes they are available or interested to work at, earlier volunteering), and send it to the admin. The form must be complete before the request can be sent, and the admin reads it as it was when sent. The admin approves or rejects with a note; the **project manager** can then assign an approved volunteer, but only to a lake that volunteer marked. After the work the manager confirms whether the volunteer contributed, and each contribution earns a certificate (plus one at 5, 10 and 25) that the admin issues and anyone can check at `/verify/<code>`. Details, endpoints and limits: [server/docs/VOLUNTEERS.md](server/docs/VOLUNTEERS.md).

### Water atlas

Open to everyone, without an account: from the landing page, the public tabs, or the **Atlas** tab of any role (`/atlas`). **Bangladesh** colours the 64 districts by water share, permanent water, change, or water lost since 1984, with a timeline of years or months that plays like a film; picking a district shows its history. Landsat (1985–2021) and Sentinel-2 (2016–2025) are kept apart, and a district too clouded to see is greyed out rather than guessed. **Dhaka** lays the city's water for each year over satellite imagery, with the 1984–2021 change and residents' reports, and follows each pilot lake month by month: open water with its uncertainty, floating plants and debris from the satellite waste model, and the patches found. The data and how to refresh it: [server/docs/ATLAS.md](server/docs/ATLAS.md).

### Pitch and documentation page (`/docs`)

Open to everyone while the admin has it switched on. One page holds the pitch deck (problem, solution, why now, demo, market, business model, traction, competition, unique advantage, go-to-market, team, vision) and the technical documentation (architecture and data-flow diagrams, tech stack, API, data layer, AI layer, security and more). The counts, the feature list ("4 of 9 running"), the installed models and the endpoint list are read from the running server each time the page opens, so they follow the app. It has search, a link for every section, a Markdown download and a print-to-PDF layout, and it works on a phone. The admin opens **Docs page** (`/docs/edit`) to switch it on or off, set a visible-from and visible-until time, edit and reorder sections (drafts stay private until published), and add team members with photos that are cropped to the same size. Without the server (the Vercel demo) the page shows the copy that ships with the app. Details, endpoints and limits: [server/docs/DOCS_MODULE.md](server/docs/DOCS_MODULE.md).

### Community pages (open to everyone, no account needed)

Residents do two things: report a problem and explore every report. The public header has two square tabs, **Report a problem** and **Explore**, and **Staff log in**; on phones the two tabs move to a bar along the bottom, as on the staff side. There is no public map page any more: `/explore/:id` opens the report form with that lake already chosen, and the report form keeps its own location map. Old `/my-reports` links open Explore on the reports sent from this device.

| Page | Description |
|---|---|
| **Report a problem** (`/report`) | Open to everyone. Two columns that fit one screen: on the left the form (photos, type of problem, date, what was seen, optional name and phone or email), on the right a lake picker and a large map for the pin. Required fields carry a red star; pressing **Send report** with one empty marks it in red with "This field is required." and scrolls to the first one. After sending, the person sees their report number and a link to follow it. |
| **Explore** (`/explore`) | Every community report, newest first, across the full width. Five tiles count and filter them: All, Yours (sent from this device, remembered by the browser), In review, Confirmed and Fixed. A row opens in place: the report on the left (its photos, or the lake's photo labelled as such, what was seen, where and when, and any AI waste check), and where it stands on the right (the status in plain words, the progress steps Submitted, Under review, Verified, Action taken and Resolved, the work on it, and every update, newest first). Only reviewers see who sent a report: everyone else sees "Reporter", and the sender sees "You". The open report and the filter are kept in the address (`?report=` and `?show=`). |

### Administration

| Module | Description |
|---|---|

## 6. Roles and Permissions

The prototype has two staff roles, **Project Manager** and **Field Coordinator**, and with the server an **Admin** and **Volunteers** (volunteers sign up themselves and the admin adds them; see the Volunteers module). Residents do not need an account; reporting and following reports are open to everyone. There is no role switcher: to use a different role, sign out and sign in again. The sign-in and register screens offer only the two staff roles, fill in demo details for the chosen one, validate the fields, and keep a `next` link so a visitor returns to the page they came from.

Each role sees only what it needs, and can do only what it is responsible for. The rules live in one table (`app/src/domain/access.js`). The sidebar, the route guard, the data each page receives, every button, and the state functions all read from it, so the app does not merely hide a button: the action is refused too. A page outside your role shows a "not part of your role" notice and a link to what you can open, and the **Settings** tab of Report & settings (account menu) lists what you can and cannot do.

**What each role is for**

| | Project Manager | Field Coordinator |
|---|---|---|
| Purpose | Decides, assigns and approves | Does the field work on assigned tasks |
| Sees | The whole programme | Only their own tasks, where their lakes are, their schedule and their expenses |

**Pages** (a page a role does not have is absent from its sidebar and blocked if opened by URL)

| Page | Project Manager | Field Coordinator |
|---|:---:|:---:|
| Sites list | Yes | No |
| Site review | Yes | No |
| Map with directions to their lakes | No | Yes |
| Satellite images | Yes | No |
| Reports (from residents) | Yes | No |
| Tasks | All | Own only |
| Schedule and meetings | All | Own only |
| Budget | Yes | No |
| Expenses | All | Own tasks only |
| Team | Yes | No |
| Progress report (Report & settings) | Yes | No |
| Ask AI (corner button) | Yes | Own tasks, no budget figures |

**Actions**

| Action | Project Manager | Field Coordinator |
|---|:---:|:---:|
| Record a review decision for a site | Yes | No |
| Verify or reject a community report | Yes | No |
| Run a satellite comparison, save a measurement | Yes | No |
| Create a task, assign or reassign it (to a field coordinator), change its deadline or estimate | Yes | No |
| Start, block or submit completion evidence on a task | No (the assignee does the work) | Own tasks |
| Approve completion and close a task, or send it back | Yes | No |
| Cancel or reopen a task | Yes | No |
| Add a note to a task | Yes | Own tasks |
| Send a reminder by email | Yes | No |
| Record an expense (pending until approved) | Yes, approved on entry | Own tasks |
| Approve or reject an expense | Yes | No |
| Edit a budget allocation | Yes | No |
| Schedule meetings and field visits | Yes | No |
| Manage team records | Yes | No |
| Generate and share a programme report | Yes | No |
| Reset the demo data (Report & settings) | Yes | No |

Sample users: Nusrat Jahan (Project Manager), Rahim Uddin (Field Coordinator).

**Residents.** A visitor without an account cannot open any staff page; those routes send them to log in. Section 7 describes what a resident can do.

## 7. The Community Experience (no account)

Residents and community members use TerraLink without an account. They see only public information, and can send reports and follow the ones sent from their device.

**Journey**

1. **Report a problem** (`/report`). One screen, form on the left and map on the right:
   - **Photo evidence:** up to 3 photos (JPG, PNG or WebP, 10 MB each). Each photo is scanned by the AI waste check as soon as it is added (see section 8). The report can only be submitted once at least one photo shows waste; otherwise the form asks for a closer photo of the waste.
   - **Details:** type of problem, the date it was seen (not in the future), and a short description.
   - **Location:** a map with a water-body selector and a pin. **Use my location** fills it from the device. A pin outside every outline is saved as a location-based report.
   - **Your details (optional):** a name and a phone number or email, seen only by reviewers. A report without them is shown to reviewers as Anonymous.
2. **Follow it** (`/explore`). Every report is listed there. The browser remembers the reports it sent, so **Yours** works without an account, on the same device. Opening a report shows its photo beside its progress: Submitted, Under review, Verified, Action taken, Resolved.

**What a report stores:** the photos, the AI-marked copies of the photos, the AI summary and its PDF, the pin, the date, the description, and the reporter's name and contact if they gave them. Reviewers see the reporter; nobody else does.

**Privacy and limits.** Without an account, nobody can open a staff page; those routes send them to log in. Signed-in staff review reports and do not submit them. Reports start as **Pending**. A manager verifies or rejects each one with a recorded reason, and a rejected report stays in the Community reports queue. A verified report becomes a field task, and the report is marked **Resolved** only when the manager completes that task with the outcome Resolved.

## 8. AI Photo Checks

TerraLink uses AI on photos in two places. They use different techniques, and this section says which is which.

### 8.1 Waste check on community report photos

When a resident adds a photo to a report, the **AI waste detection** window scans it and returns:

- green boxes drawn on the areas that look like waste, each with a label and a confidence;
- a waste type (for example plastic and packaging, mixed household garbage, construction debris);
- the share of the photo covered, a severity (Low, Medium or High) and a recommended action;
- an **AI-marked copy** of the photo, saved with the report, and an **A4 PDF** of the detection that reviewers can download.

The result is saved on the report (`aiAnalysis`). Reviewers see the AI-marked photos with the report's photos, and the same data drives the waste hotspots on the satellite page (section 9).

**What it is.** With the FastAPI backend, the trained detector (RF-DETR Nano) checks the photo on the server. In the browser-only demo two parts share the work: **CLIP ViT-B/32**, the same model as the cleanup check in 8.2 and with the same 30% cut-off, says whether the photo shows waste, and `app/src/features/community/services/wasteDetection.js` marks the busiest, least natural-looking regions with boxes. So in the demo the boxes, coverage and severity are estimates from colour and texture. The model is about 89 MB and is downloaded once, on the first photo check. If it cannot be loaded (no connection, data saver on, or more than 90 seconds), colour and texture alone decide, and the result says so. The file name never affects the result.

### 8.2 Before-and-after cleanup check on task photos

When a field coordinator finishes a task, the cleanup check compares the problem photo with the after-photos using a real, pre-trained vision model.

- **Model:** OpenAI's **CLIP ViT-B/32** (a Vision Transformer, not a convolutional network), run **in the browser** with Transformers.js. Photos never leave the device. The quantised vision half is about 89 MB, downloaded once and cached by the browser.
- **How it decides:** each photo becomes an image embedding and is compared with text descriptions of waste (garbage pile, scattered litter, polluted bank, floating plastic) and of clean places (clean shoreline, clear water, clean green area, clean street). The description embeddings were computed once and saved in `app/src/data/clipLabels.json`. The **waste probability** is the share of probability that falls on the waste descriptions.
- **Field coordinator side:** every after-photo is checked as soon as it is added. If the AI still sees waste (waste probability of 55% or more), **Send for review** stays off until the photo is replaced. If the model cannot run, the manager checks the photo instead.
- **Manager side:** under **Review**, **Check photos with AI** compares the report photo ("Before") with the after-photos and gives one line: the verdict, **Cleared**, **Partly cleared** (30% to 55%) or **Not cleared** (55% or more), how sure it is, the waste before and after, and how far from the report spot the work was sent (amber above 150 m). Any after-photo that still shows waste makes the verdict Not cleared.
- **The AI suggests; the manager decides.** The verdict picks the matching result (Resolved, Partly resolved, Not resolved), which the manager can change, and it is saved with the decision. Only the project manager can approve and close the task.

The "Before" photo is the report the task was opened from. For a task created from a site review, which has no report of its own, it is the newest photographed, non-rejected report on the same water body from before the work was submitted.

## 9. Satellite and Aerial Imagery

### 9.1 Measuring change

Sentinel-2 scenes are compared by NDWI to measure water area on two dates, with stated uncertainty. The method is described in section 14 ("Measuring water area").

### 9.2 Sharpened satellite images

Sentinel-2 true-colour pixels are 10 m wide, so the raw image looks soft. TerraLink applies a **Sharpen** step to the *displayed* image:

1. a per-channel **contrast stretch** between the 1st and 99th percentile of each band;
2. a small **saturation** lift (about 15%);
3. an **unsharp mask** (each pixel plus 0.8 times its difference from the 3×3 neighbourhood mean).

It runs in the browser on a canvas (`app/src/features/compare/services/imageEnhance.js`). It is on by default in the satellite comparison viewer, with a **Sharpen** toggle, and is also used in the 5× zoom of a waste hotspot and in the site PDF. It is classic image processing: it only redistributes the brightness of pixels that were measured, **adds no detail and uses no AI**, and the images are captioned "contrast-stretched and sharpened". The NDWI water measurement is calculated from the raw bands and never from the sharpened picture.

### 9.3 Waste hotspots on the satellite page

On the satellite comparison page, every community report at that water body in which the AI found waste is pinned at its GPS position on the later image (and on a high-resolution aerial view). The scanning sweep that plays over the image is a visual effect: the hotspots come from the geotagged, AI-checked ground photos, because a 10 m satellite pixel is too coarse to show the waste itself.

Selecting a hotspot opens an **evidence chain** of three images, each with its real source and date:

| Step | Image | Source |
|---|---|---|
| **1. Where** | Sentinel-2 crop at 5× zoom, sharpened, with the spot marked | Copernicus Sentinel-2, 10 m |
| **2. Closer** | Aerial photo of the same spot with the report radius marked, plus the capture date and sensor | Esri World Imagery, about 0.3 to 0.6 m |
| **3. What** | The AI-marked ground photo from the report | The resident's photo and the waste check in section 8.1 |

The **Site report PDF** collects the satellite images, the measurement, the hotspots and a plain-language summary. Aerial imagery is a mosaic, so its date is often older than the Sentinel-2 scene; the card says when an aerial photo was taken before the report.

## 10. TerraLink Copilot (Assistant)

**TerraLink Copilot** answers free-text questions about lakes, tasks, reports, expenses, meetings and the team, using only the records that role is allowed to see.

- **Languages:** questions can be typed in **English, Bangla or Banglish** (for example "কোন কাজ বাকি?", "amar kaj ki?", "which task is overdue"). Answers are written in English. Lake names are recognised in English and in Bangla script.
- **Role-based access:** each answer is labelled *Public lake information*, *Your own data*, *Confidential · manager only*, *Team records · admin* or *Not permitted*, with source chips that name the records used. The project manager gets everything, including budgets, all expenses, team workload and who reported what. A field coordinator gets only their assigned work: their own tasks, budget and expenses, the lakes those tasks are at and the reports linked to them. The admin gets team members and accounts only. Anything outside the role is declined with a reason.
- **Conversation:** it remembers the lake from the previous question (so "and what work is open there?" works), suggests follow-up questions, and can show the relevant photos in an answer.
- **Honest by design:** when the information is not in the workspace it says so instead of guessing.

**How it works.** There are two engines, and the page says which one answered.

- **In the browser demo** the Copilot is a **rule-based engine** (`app/src/features/assistant/engine/assistantEngine.js`). It matches the intent of a question from English, Bangla and Banglish keywords, then builds the answer from the live workspace state. Nothing you type leaves your device, and it is not a general-purpose chatbot. It answers the questions it has a rule for and says so when it does not understand.
- **With the server** a question is turned into a read-only database query by a language model: Google Gemini first (several keys can be set, and the next is used when one runs out), then a small local model served by Ollama, and the rule-based engine last. Names are removed from the question before it leaves the server, and only the question and the query are sent, never the rows. The query is checked by a four-layer guard and runs through a separate database login that can only read role-filtered views. Document questions use Gemini embeddings. Choosing the local model keeps everything on your own machine.

Sample questions for testing are in `app/docs/copilot-test-questions.txt`.

A Bangla-language assistant grounded on workspace records is still on the roadmap (section 22): questions can be asked in Bangla, but answers are written in English.

---|---|---|
| Task creation or reassignment | The assignee gets a branded email with an **iCalendar invitation** for the deadline (Gmail and Outlook show Yes / Maybe / No), an **Add to Google Calendar** link and a directions link | Email (SMTP) |
| Task submitted for verification | The project manager is emailed that the work is ready to review (when the task's email notification is on) | Email |
| Task drawer | **Email reminder** to the assignee | Email |
| Task drawer or site page | **Create meeting**: a Google Calendar event with a **Google Meet** link, invitations to every guest, and a branded email with the link | Google Calendar, Google Meet, Email |
| Budgets | The manager is emailed the first time approved spending passes a site's planned allocation | Email |
| Reports | **Download PDF**, or **Send**: each person gets a subject, a summary table and the PDF as an attachment | Email, jsPDF |
| Discord (optional, runs with `npm run dev`) | One forum post per water body, updated when its status, reports, measurements, decisions or tasks change; `/status` shows the current state | Discord bot |

### Email

- Email is sent through **SMTP** (Gmail with an app password, or any SMTP host) by a small server endpoint: the local data server during `npm run dev` / `npm run preview`, or the `app/api/email.js` serverless function on Vercel. Both use the same code (`server/node/src/email/emailService.js`, Nodemailer), so the SMTP credentials stay on the server and are never bundled into the browser.
- Every link in an email or calendar event (open the task, the budget page or the reports page) points to the deployed site, `https://terralink-probah.vercel.app` by default, even when the email is sent while running locally. Set `VITE_APP_URL` to use another domain.
- If SMTP is not configured, TerraLink falls back to **EmailJS** from the browser. If neither is configured, the action shows "Email is not set up" and records a Failed entry.
- Over SMTP, assignment emails carry an iCalendar `REQUEST` attachment, so the deadline appears in the assignee's calendar without anyone pressing "add to calendar" (EmailJS cannot attach one, so that fallback sends the email without the invitation). Report emails carry the PDF as an attachment.

### Google Calendar

- Uses **Google Identity Services** (OAuth, scope `calendar.events`). The first time an action needs it, Google asks the manager to sign in; the access token is then kept for the browser session and events are created directly in the manager's primary calendar, with a reminder.
- The **Add to Google Calendar** link in the assignment email opens a prefilled Google Calendar page, so it works for the assignee without any setup. Creating a meeting needs `VITE_GOOGLE_CLIENT_ID`, because the event is created in the manager's own calendar; without it the action reports that Google Calendar is not set up.

### Google Meet

- **Create meeting** (task drawer, or *Schedule field verification visit* on a site) asks for a title, date, start time, duration, agenda and guests. Team members are offered as one-click guests and any other email address can be added.
- TerraLink creates the Calendar event with a **Google Meet** conference request. Google sends each guest its own invitation and puts the event in their calendar, then TerraLink emails every guest a branded message with the Meet link and the calendar link.
- The meeting is saved in the workspace with its Meet link and calendar link, and the task's history shows the Google Meet creation and each guest's email. If Google does not return a Meet link, the meeting is reported as failed instead of being shown as created.
- The Meet link belongs to the Google account the manager signs in with.

Failures never break the app. Missing keys, a cancelled Google sign-in or a quota error are shown next to the action and recorded in the history.

## 12. Real Services and Simulated Data

TerraLink is open about what is real and what is illustrative.

| Component | Status |
|---|---|
| Satellite basemap (Esri World Imagery) | Real |
| Street basemap (OpenStreetMap) | Real |
| Water-body outlines (OpenStreetMap way and relation geometry) | Real, community-mapped and unverified |
| Mapped area (calculated from the outline) | Real calculation |
| Dated Sentinel-2 L2A scenes, read from the public archive in the browser | Real imagery |
| Water area measured by NDWI in a satellite comparison | Real measurement (browser or FastAPI worker via Earth Search STAC + optional Google Dynamic World), with stated uncertainty |
| Satellite waste segmentation (debris, water hyacinth, oil) | Real ONNX model (SegFormer-B0 / U-Net R34) in the FastAPI worker when weights are installed in `server/models/` |
| Photo evidence and community reports you submit | Real, stored in Postgres + Storage when the FastAPI backend runs (or browser/Node local storage in demo mode) |
| Email delivery (SMTP, or EmailJS as a fallback) | Real, when configured |
| Google Calendar events and Google Meet links | Real, when configured |
| Water-area change | Real only where a comparison has been run and saved |
| Site classifications (for example "No change") | Sample data (until comparisons or manager decisions are recorded) |
| Three seeded community reports | Sample data, without photos |
| Team members, tasks, budgets and expenses | Sample data (seeded for local demos; real Postgres persistence when running the FastAPI backend) |
| TerraLink Copilot | Real answers from Postgres via Gemini text-to-SQL (`POST /api/v1/assistant/ask`, 4-layer read-only guard, no DB rows sent to Gemini) when `GEMINI_API_KEY` is set. Extra keys in `GEMINI_FALLBACK_API_KEYS` take over when one runs out; then Qwen2.5-Coder 3B on local Ollama ([`ml/raw_model`](ml/raw_model/README.md)); rule-based browser engine as the last fallback |
| Waste check on report photos (section 8.1) | Real ONNX model (RF-DETR Nano) on the FastAPI backend when weights are installed; CLIP in the browser in demo mode, with boxes placed by a colour and texture heuristic |
| Before and after cleanup check (section 8.2) | Real pre-trained model (CLIP ViT-B/32) run in the browser, used zero-shot and not trained on TerraLink data |
| Sharpened satellite images (section 9.2) | Real image processing for display only; adds no detail |
| Aerial photos (Esri World Imagery) | Real imagery; the mosaic date can be older than the Sentinel-2 scene |
| Discord updates | Real, when the bot is configured |
| Authentication | Real accounts (Supabase Auth, staff added by the admin, volunteers sign up themselves) when the backend runs; in the browser-only demo, a demo role chosen by email with no real password |

All sample content is labelled **Sample** in the interface. A prototype banner is shown across the workspace.

## 13. Technology Stack

| Layer | Technology |
|---|---|
| UI framework | React 19 |
| Build tool | Vite 8 |
| Styling | Tailwind CSS 4 with a custom design theme |
| Routing | React Router 7 (lazy-loaded routes, URL-driven drawers and forms) |
| Maps | Leaflet with React Leaflet |
| Satellite analysis | Earth Search STAC catalogue, geotiff.js (Cloud Optimized GeoTIFF range reads), proj4 (UTM projection); no backend |
| Aerial imagery | Esri World Imagery tiles and its identify service for the capture date and sensor |
| Charts | Lightweight SVG charts |
| Icons | Lucide (monochrome) |
| Email | Nodemailer over SMTP (Gmail) on the local data server or a Vercel function; EmailJS browser SDK as a fallback |
| Calendar and meetings | Google Identity Services, Google Calendar API v3 (events and Google Meet conferences), iCalendar invitations |
| AI in the browser | Transformers.js (Hugging Face) running OpenAI CLIP ViT-B/32 (ONNX, 8-bit); canvas image processing |
| Local server | A Vite plugin (Node) that shares the workspace, stores uploaded photos and sends email during dev and preview |
| Discord | discord.js bot started with the dev server |
| PDF | jsPDF and jspdf-autotable, loaded only when a PDF is made |
| Typography | IBM Plex Sans (interface), Hind Siliguri (Bangla) |
| Quality | ESLint with React Hooks and React Refresh rules |
| Hosting | Vercel (single-page application rewrites and the email function in `app/api`) |

## 14. Architecture

TerraLink is a React single-page application that runs in two modes.

- **With the backend** (`VITE_API_URL` set at build time) the app talks to the FastAPI + Supabase server in `server/app`: real sign-in, a Postgres database, photo storage, a job worker, email, and the AI services. The server holds every record and enforces the rules (who may do what, no self-review, budget arithmetic); the browser shows them and polls for changes. See [`server/README.md`](server/README.md) and [`server/docs/DEPLOY.md`](server/docs/DEPLOY.md).
- **Without it** (the live demo) everything runs in the browser: satellite measurement, photo checks and the Copilot. A small Node backend in `server/node`, which `npm run dev` and `npm run preview` start as Vite plugins, adds a shared workspace file, uploaded photo files and an SMTP email endpoint, so several browsers on one machine share the data. A production build never includes it. On a static host such as Vercel only the email function (`app/api`) exists and each browser keeps its own workspace, so a report sent from one browser is not seen from another.

**State management**
- A single `AppContext` uses `useReducer` to hold sites, review decisions, tasks, meetings, expenses, budgets, team members and notification logs.
- Workspace state is saved to `localStorage` under `terralink.workspace.v3`, so work is kept across page reloads and screens. When the local data server is running it is also saved to `server/node/local-data/workspace.json` with a revision number: every action is applied to the newest saved copy and other users' changes are pulled every few seconds, so a manager and a coordinator on different browsers see the same data. Photos are kept in IndexedDB and uploaded to `server/node/local-data/uploads`.
- Decisions recorded on a site override that site's sample status. Every module (sites list, review queue, field map and reports) reads from the same state.

**Services layer**
- `services/email.js`: sends through the SMTP endpoint when it is configured, otherwise through EmailJS, with safe failure handling.
- `services/automation.js`: what happens on its own when work is created or finished (assignment email with a calendar invitation, completion notice, budget alert) and the Google Meet meeting flow.
- `services/calendar.js`: Google OAuth token flow, event creation with Google Meet requests, iCalendar invitations and the prefilled Add to Google Calendar link.
- `services/cleanupAi.js`, `services/wasteDetection.js`, `services/imageEnhance.js`: the before-and-after cleanup check, the waste check on report photos and image sharpening (sections 8 and 9).
- `utils/assistantEngine.js`: how the Copilot understands a question and builds its answer (section 10).
- `services/reportPdf.js`: builds the report PDF, for download and as an email attachment.
- Every outbound email and calendar action writes a structured entry that the task or meeting drawer shows as its history.

**Routing and navigation**
- One navigation configuration drives both the sidebar and the page titles.
- Role-restricted routes are guarded by the access table.
- Drawers and forms are driven by the URL (for example `/tasks?task=TL-104` or `/schedule?new=field_visit&site=pond-a`), so any record or action can be linked directly from another module.

**Time and locale**
- Dates and schedules use the Asia/Dhaka time zone.
- Currency is shown in Bangladeshi Taka, with Bangla numeral formatting where helpful.

### Measuring water area

The comparison runs in the browser; there is no backend.

1. **Find scenes.** The Earth Search STAC catalogue lists Sentinel-2 L2A scenes whose footprint fully covers the outline within the chosen window (7 to 60 days). Clear scenes (scene cloud cover of 20% or less) are preferred, then the one closest to the requested date. The real acquisition date and scene ID are shown.
2. **Read pixels.** Only the window around the water body is downloaded from the Cloud Optimized GeoTIFFs (bands B03 green, B08 near-infrared, the scene classification and true colour), using HTTP range requests.
3. **Classify water.** A pixel inside the outline, plus a 10 m tolerance for geolocation error, is water when NDWI = (Green - NIR) / (Green + NIR) is above 0. Cloud, shadow, no-data, cirrus and snow pixels are left out. The reflectance offset that some scenes carry is detected from the data, because the catalogue flag is unreliable.
4. **Cross-check.** ESA's own scene classification gives an independent water area for the same pixels. If the two disagree by more than a quarter, the image is marked Limited.
5. **Report the difference.** Change = later - earlier, percent = change / earlier x 100 (unavailable when the earlier area is zero). The uncertainty is half the area of water pixels that touch non-water pixels. A difference inside the combined uncertainty is reported as "No measurable change" instead of a decrease or increase.
6. **Decline when the data cannot support it.** Under one hectare, no usable scene, an unusable image, or dates that are more than 45 days apart in the seasonal cycle are reported as not reliable or flagged as indicative.

Results are cached in the browser, so a repeated comparison takes seconds. The first run for a pair takes about half a minute on a typical connection. This is a screening measurement from 10 m pixels, not a survey, and it cannot see floating plants, very turbid water, or the cause of any change.

## 15. Project Structure

The frontend (`app/`) and the backend (`server/`) live side by side.

```
Terralink/
├── README.md
├── app/                        Frontend: React + Vite (Vercel deploys with app/ as the root)
│   ├── index.html
│   ├── vite.config.js          Also starts the local backend from server/node during `npm run dev`
│   ├── jsconfig.json           The @ import alias (@ = src/)
│   ├── vercel.json
│   ├── api/                    Vercel functions for email (they reuse server/node/src/email)
│   ├── docs/                   DEMO_SCRIPT.md, copilot-test-questions.txt
│   ├── public/                 Favicon and the TerraLink logos (brand/)
│   └── src/
│       ├── main.jsx, index.css, assets/
│       ├── app/                App shell: routes (App.jsx) and layouts (top bar, phone tab bar, public layout)
│       ├── store/              Shared workspace state (AppProvider, useApp), server sync, email automations
│       ├── features/           One folder per feature. Pages sit at the folder root;
│       │   │                   components/, hooks/, services/ and utils/ inside are private to the feature.
│       │   ├── assistant/      Copilot chat and its answer engine
│       │   ├── auth/           Sign-in and registration
│       │   ├── budget/         Budget page, allocations and expenses
│       │   ├── community/      Report a problem, Explore, community reports, AI waste check
│       │   ├── compare/        Satellite and aerial comparison, site PDF
│       │   ├── field-map/      Coordinator map
│       │   ├── landing/        Landing page and its 3D scenes
│       │   ├── meetings/       Meeting scheduling
│       │   ├── notifications/  Notification bell and communication history
│       │   ├── progress-report/ Progress report preview, PDF and sharing
│       │   ├── settings/       Report & settings page, account settings
│       │   ├── sites/          Sites register and site details
│       │   ├── tasks/          Task list, task drawer, workflow, AI cleanup check
│       │   └── team/           Team page and member form
│       ├── domain/             Pure business rules: statuses, roles and access, budget, schedule, waste severity
│       │                       (no browser code, so the Discord bot can use them too)
│       ├── data/               Seed data: water bodies, pilot sites, tasks, team, meetings, sample reports
│       └── shared/             Reusable building blocks used by every feature
│           ├── components/     Button, Badge, Logo, Toast, Lightbox, photo picker
│           ├── hooks/          useNotice, useClickOutside, useLocalStorage, usePhoto
│           ├── services/       Email, calendar, aerial imagery, photo storage, local server client, CSV and downloads
│           └── utils/          Dates, currency, maps and directions, links
├── n8n/                        n8n workflows: the timed jobs and the WhatsApp update (n8n/README.md)
└── server/                     Backend
    ├── node/                   Runs today with `npm run dev`: workspace and photo API, SMTP email, Discord bot
    │   ├── index.js            Entry point used by app/vite.config.js
    │   ├── src/                localDataServer.js, discordBot.js, email/emailService.js, paths.js
    │   └── local-data/         Saved workspace and uploaded photos (git-ignored)
    ├── app/                    FastAPI + Supabase backend (structure only, no code yet):
    │                           api/v1/routes, core, db, schemas, services, repositories, integrations
    ├── supabase/migrations/    Database migrations
    ├── tests/
    ├── requirements.txt
    ├── .env.example            SMTP, Discord and Supabase settings (copy to server/.env)
    └── README.md
```

Imports flow one way: `app` → `features` → `store` / `shared` → `domain` / `data`. A feature uses another feature only through files at that feature's root (for example, tasks opens `features/budget/ExpenseFormModal`), never through its private folders.

## 16. Getting Started

There are two ways to run TerraLink:

| Way | What runs | What you need |
|---|---|---|
| **Quick demo** | The app alone, with a small Node server for shared data | Git and Node.js |
| **Full stack** | The app, the FastAPI backend, the database, sign-in and the photo model, all on your machine | Git, Node.js, Docker, the model files |

The commands are for macOS and Linux. On Windows, use WSL.

### Prerequisites

- [Git](https://git-scm.com/)
- [Node.js](https://nodejs.org/) 22 or later (the app builds on 20.19, but its tests need a newer one)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/), running. Full stack only
- For the full stack: `make` and any Python 3, to copy the model files into place (macOS has both with the Command Line Tools)
- Python 3.12, only to run the backend tests

### Get the code

```bash
git clone https://github.com/AfrinJahanEra/TerraLink.git
cd TerraLink
(cd app && npm install)
(cd server/node && npm install)
```

### Quick demo

```bash
cd app
npm run dev
```

Open `http://localhost:5173` and choose a role on the sign-in screen. There are no accounts or passwords, and nothing else to set up. If you set up the full stack earlier, empty `VITE_API_URL` in `app/.env.local` to get the demo back.

### Full stack

**1. Get the model files.** They are too large for git. Ask a teammate for the `models` folder, then copy the files into place from the `server` folder (the checksums are verified):

```bash
cd server
make models FOLDER=/path/to/models
```

If the weights have been published to the team's private Hugging Face repository, you can download them instead, with a token that can read it in `server/.env` (`HF_TOKEN=`):

```bash
pip install huggingface_hub
python3 ../ml/fetch_models.py --from-hf <owner>/terralink-models --env-file .env
```

Without the model files everything else still works, but photos cannot be checked, so residents cannot send a report.

**2. Start the database and sign-in** (Supabase, run through `npx`, so there is nothing to install). Stay in `server`. The first start downloads several Docker images, applies the database migrations and loads the sample lakes and the first admin account:

```bash
npx supabase@3.6.0 start
```

**3. Create the two settings files.** Print the local keys:

```bash
npx supabase@3.6.0 status -o env | grep -E '^(ANON_KEY|SERVICE_ROLE_KEY|JWT_SECRET)='
```

Create `server/.env`:

```bash
cp -n .env.example .env
```

In it, fill in these three lines, without quotes. The other lines can stay as they are.

| In `server/.env` | Copy the value of |
|---|---|
| `SUPABASE_ANON_KEY` | `ANON_KEY` |
| `SUPABASE_SERVICE_ROLE_KEY` | `SERVICE_ROLE_KEY` |
| `SUPABASE_JWT_SECRET` | `JWT_SECRET` |

Then create `app/.env.local` with these three lines, using the same `ANON_KEY`:

```bash
VITE_API_URL=http://127.0.0.1:8000/api/v1
VITE_SUPABASE_URL=http://127.0.0.1:54321
VITE_SUPABASE_ANON_KEY=<ANON_KEY>
```

Only the anon key goes in the app. The service role key and the JWT secret must never be in a `VITE_` variable.

**4. Start the backend** (the API and its background worker) from `server`, and leave it running:

```bash
docker compose up --build
```

**5. Start the app** in a second terminal, from the project folder:

```bash
cd app
npm run dev
```

Open `http://localhost:5173` (use `localhost`, not `127.0.0.1`: the API accepts only that address by default).

**6. Sign in.** The local database comes with one admin account. Its email and password are under [The seeded demo admin](server/docs/PHASE_1.md#the-seeded-demo-admin). As the admin, open **Team**, choose **Add member**, and create a project manager and a field coordinator. **Temporary password** is the quickest way to give them sign-in. With **Invite link by email**, the message does not leave your machine: read it at `http://127.0.0.1:54324`. Use a private window to be signed in as two people at once.

| Address | What is there |
|---|---|
| `http://localhost:5173` | The app |
| `http://127.0.0.1:8000/docs` | The API and its documentation |
| `http://127.0.0.1:54323` | Supabase Studio: browse the database |
| `http://127.0.0.1:54324` | The local inbox for invitation and password emails |

**7. Stop it.** Press Ctrl+C in both terminals, then run this from `server`. Your data is kept for next time.

```bash
npx supabase@3.6.0 stop
```

Stop it when you are not using it: Supabase listens on your network with keys that are the same on every machine.

### After pulling new changes

Run `npm install` again in `app` and `server/node`. Then, from `server`, restart Supabase so it picks up configuration changes, apply new database migrations, and rebuild the backend:

```bash
npx supabase@3.6.0 stop
npx supabase@3.6.0 start
npx supabase@3.6.0 migration up
docker compose up --build
```

To throw your local data away and start again from the seed, run `npx supabase@3.6.0 db reset`.

### Run the tests

| What | From | Command |
|---|---|---|
| App tests | `app` | `npm test` |
| App lint and production build | `app` | `npx eslint src` and `npm run build` |
| Node backend tests | `server/node` | `npm test` |
| Backend tests that need no database | `server` | `make test` |
| Database tests (needs Docker) | `server` | `make test-db` |
| Database migrations (needs Docker) | `server` | `make check-migrations` |
| Backend image, API and worker (needs Docker) | `server` | `make smoke` |

The `make` commands for the backend need a Python 3.12 environment, created once in `server`:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Activate it again (`source .venv/bin/activate`) in each new terminal. The Docker tests use their own throwaway database, so they do not touch your data.

### If something goes wrong

| What you see | What to do |
|---|---|
| "Sign-in failed. Try again in a moment." | Restart Supabase (`stop`, then `start`) so it reads the current configuration |
| The app still asks you to choose a role | `app/.env.local` is missing `VITE_API_URL`, or `npm run dev` was not restarted after you added it |
| Photos say the photo check is not set up | Do step 1, then run `docker compose restart api` from `server` |
| `port is already allocated` | Another Supabase project or an earlier run is still using the port. Stop it first |
| `brew install supabase` says the Command Line Tools are outdated | You do not need it: use `npx supabase@3.6.0` as above |

## 17. Environment Configuration

This section covers the optional integrations (email, Calendar and Meet, Discord). The settings the full stack needs are in section 16.

Settings live in two files, both ignored by git and never uploaded to Vercel. Copy the example next to each and fill in what you need:

- `app/.env` (from `app/.env.example`): the `VITE_` variables. They are built into the browser code, so none of them is a secret.
- `server/.env` (from `server/.env.example`): the backend's `SMTP_*`, `DISCORD_*` and `APP_URL`. Only the local backend and the Vercel function read them; they are never sent to the browser. Older setups that put them in `app/.env` keep working.

| Variable | Needed for | Description |
|---|---|---|
| `SMTP_USER` | Email | The address emails are sent from (a Gmail account works) |
| `SMTP_PASS` | Email | Password for that account. For Gmail use a 16-character **app password**; spaces are ignored |
| `SMTP_HOST` | Optional | SMTP host. Default `smtp.gmail.com` |
| `SMTP_PORT` | Optional | Default `465` (TLS) |
| `SMTP_FROM_NAME` | Optional | Sender name. Default `TerraLink` |
| `SMTP_REPLY_TO` | Optional | Reply-to address |
| `ALLOW_PUBLIC_DEMO_EMAIL`, `DEMO_EMAIL_RECIPIENTS` | Email from the public demo (Vercel) | Off unless both are set. The demo has no login, so it only writes to the listed addresses, or to whole domains written as `@example.org`, separated by commas |
| `VITE_GOOGLE_CLIENT_ID` | Calendar and Google Meet | Google Cloud OAuth Web client ID |
| `DISCORD_TOKEN`, `DISCORD_APP_ID`, `DISCORD_GUILD_ID`, `DISCORD_FORUM_CHANNEL_ID` | Discord bot | All four are needed; without them the bot is skipped |
| `VITE_APP_URL` | Optional | The address that links in emails and calendar events open. Default `https://terralink-probah.vercel.app`, so a message sent from a local machine never links to `localhost` |
| `APP_URL` | Optional | Address used in Discord links. Default `http://localhost:5173` |
| `VITE_EMAILJS_PUBLIC_KEY`, `VITE_EMAILJS_SERVICE_ID`, `VITE_EMAILJS_TEMPLATE_ID` | EmailJS fallback | Used only when SMTP is not configured |
| `VITE_EMAILJS_TEMPLATE_TASK_ASSIGN_ID`, `VITE_EMAILJS_TEMPLATE_OVER_BUDGET_ID`, `VITE_EMAILJS_TEMPLATE_TASK_COMPLETE_ID`, `VITE_EMAILJS_TEMPLATE_REPORT_SUMMARY_ID`, `VITE_EMAILJS_TEMPLATE_MEETING_INVITE_ID`, `VITE_EMAILJS_TEMPLATE_TASK_REMINDER_ID` | Optional | Per-notification EmailJS templates |
| `VITE_EMAILJS_REPLY_TO` | Optional | Reply-to address for EmailJS email |

**EmailJS fallback.** Template variables: `to_name`, `to_email`, `subject`, `message`, `notification_type`, `task_id`, `task_title`, `site_name`, `assignee_name`, `due_date`, `action_url`. For the report email, create a template (set it as `VITE_EMAILJS_TEMPLATE_REPORT_SUMMARY_ID`, or use the default) with To = `{{to_email}}`, Subject = `{{subject}}`, and an HTML body that contains `{{{message_html}}}` (three braces, so the table is not escaped). Under Attachments add a **Variable attachment** with parameter `report_pdf` and file name `{{report_filename}}`. EmailJS cannot attach a calendar invitation, so only the SMTP path sends one.

**Google Calendar and Google Meet setup**
1. Create a project in Google Cloud Console and enable the **Google Calendar API**.
2. Configure the OAuth consent screen. While it is in Testing, add each manager's Google account as a test user.
3. Create an OAuth client ID of type **Web application**. No client secret is used.
4. Add `http://localhost:5173` and your deployed domain as Authorized JavaScript origins.
5. Set `VITE_GOOGLE_CLIENT_ID` and restart the development server.

Never commit `.env` files. The `VITE_` variables are exposed to the browser, and none of them is a secret server credential.

## 18. Deployment

The project deploys to Vercel as a static single-page application.

1. Import the repository into Vercel and set the root directory to `app`.
2. Framework preset: Vite. Build command: `npm run build`. Output directory: `dist`.
3. Add the environment variables from section 17 in the Vercel project settings.
4. Add the production domain to the Google OAuth Authorized JavaScript origins.

`vercel.json` contains the rewrite rule that sends every route to `index.html`, so direct links such as `/tasks?task=TL-104` work.

Add the `SMTP_*` variables in Vercel too: the `app/api/email` function reads them on the server. That function shares its SMTP code with the local backend in `server/node`, outside the `app` root directory, so keep Vercel's **Include files outside the root directory in the Build Step** option on (it is on by default). The deployed demo has no shared-workspace server, so each browser keeps its own data and uploaded photos (section 14).

## 19. Demonstration Guide

A timed 5 to 7 minute walkthrough is available in [`app/docs/DEMO_SCRIPT.md`](app/docs/DEMO_SCRIPT.md). Recommended path:

1. **Sidebar:** sign in as Project Manager and read the counts beside Resident reports, Tasks and Budget: they show what is waiting.
2. **Report form:** open `/report` while signed out, pick Dhanmondi Lake, submit a photo report without signing in, and follow it under **Explore**, where it is marked Yours. Watch the AI waste check mark the photo before the report can be sent.
3. **Community reports:** sign in as Project Manager, check the evidence and verify the report.
4. **Satellite comparison:** pick a water body and two dates, read the measured water area and its uncertainty, and save it to the site record.
5. **Tasks:** from the verified report, create a task, assign it, and set the estimated cost.
6. **Sign out and sign in as Field Coordinator:** start the work, add an expense (it stays pending), and submit completion photos.
7. **Verification and cost:** as Project Manager, approve the expense, send the work back once, then approve it with the outcome Resolved. Run the AI cleanup check on the after-photo, then show the before and after photos and the report marked Resolved.
8. **TerraLink Copilot:** ask "কোন কাজ বাকি?" and "কোন task overdue?".
9. **Reports:** generate the report, download the PDF and send it to a person by email.
10. **Meeting:** from a task, create a Google Meet and show the invitation email and the Meet link in the task's history.

Edge cases worth showing: Gol Talab (insufficient data because it is under one hectare), a report pinned outside every outline (saved as a location-based report), a rejected report (kept in the review queue), and a reduced budget allocation (over-budget state).

## 20. Design Principles

- **Professional and calm:** light interface, restrained shadows and a deep green navigation rail.
- **One accent colour on the community side:** teal for actions and progress, slate for everything else, amber only for "needs attention".
- **Colour carries meaning:** status is shown with small indicator dots on neutral labels. Red is kept for real problems such as overspending and failures.
- **Monochrome iconography:** consistent neutral icons, no decorative imagery and no emoji.
- **Honest data labelling:** sample values are marked as sample data, and a figure that has not been measured is shown as "Not yet measured".
- **Responsive:** built for laptops and tablets, with a collapsible sidebar that adapts to screen height.
- **Accessible:** semantic headings, labelled controls, keyboard focus states and reduced-motion support.
- **Bilingual:** English interface with Bangla assistance and Bangla currency formatting.
- **Usable on a phone:** the public report form and map work at phone width, because residents report from the field.

## 21. Responsible Use and Limitations

- A change seen in imagery, or a photo from a resident, is **a reason to investigate**. It is not proof of encroachment, ecological loss or legal non-compliance. Field verification and human judgement are always required.
- Optical satellite imagery is affected by cloud, shadow, seasonal water levels and resolution limits. TerraLink picks the clearest scene, leaves cloud and shadow pixels out, and reports how many usable pixels there were. A water body under one hectare, or a comparison whose dates are far apart in the seasonal cycle, is reported as not reliable.
- Site classifications, tasks, budgets and team records in this prototype are **sample data**.
- Data is kept in the browser (local storage and IndexedDB). When the local data server runs, the workspace and uploaded photos are also saved in `server/node/local-data` and shared by everyone using that server. On a static host such as Vercel, data stays in each browser and is not shared between devices. **Reset** under Sample data in Report & settings restores the original sample workspace and removes uploaded photos.
- Water-body outlines come from OpenStreetMap contributors and are simplified. They are not an official survey, so each boundary is marked unverified.
- A water body under about one hectare is only a few 10 m satellite pixels wide. TerraLink marks such sites (Gol Talab) as Insufficient data and points to field evidence instead.
- A verified community report means its evidence was reviewed. It does not by itself establish the condition of the whole water body.
- TerraLink Copilot answers only from workspace records and cannot answer general questions. In the browser demo it is a rule-based engine; with the server a language model writes a read-only query, which is checked and filtered by role, and a small model can miss or misread a question, so check important figures.
- In the browser-only demo the AI waste check is a general vision model, not one trained on waste. In our benchmark it found 97% of waste photos but also flagged 44% of clean scenes, so a reviewer must look at the photo. The server's trained detector flagged 1.5%.
- The cleanup check uses a general-purpose vision model that was not trained on Bangladeshi water bodies. It gives a probability, not proof; it suggests and the manager decides. Its location check relies on the position the device reports.
- Sharpening makes satellite images easier to read but adds no information, and it is never used for the water-area measurement.

## 22. Roadmap

| Phase | Planned capability |
|---|---|
| Data | Validate the NDWI measurement against surveyed boundaries and add MNDWI, multi-year trends and scheduled monitoring |
| Platform | Offline drafts for field coordinators, push notifications, and multi-organisation accounts (the backend, shared database, photo storage and sign-in are built) |
| Field | Offline-capable mobile capture, photo EXIF location checks and duplicate-report detection |
| Intelligence | Validate the satellite waste model on Bangladeshi lakes (it learned on sea scenes and has no local ground truth yet), and a Bangla language model assistant grounded on workspace records |
| Finance | Approval workflows, receipts and donor-specific budget lines |
| Reporting | Scheduled reports, donor templates and data export |
| Collaboration | Reporter follow-up by SMS, and multi-organisation sharing |

## 23. Team

| Member | Role | Contact |
|---|---|---|
| Afrin Jahan Era | Full-Stack Developer and Product Design | [GitHub](https://github.com/AfrinJahanEra) · [LinkedIn](https://www.linkedin.com/in/afrin-jahan-era-054b22417/) |

Institution: Islamic University of Technology (IUT), Bangladesh.

## 24. Acknowledgements and Data Attribution

- **Sentinel-2 L2A** scenes: contains modified Copernicus Sentinel data, served by the [Earth Search](https://element84.com/earth-search/) catalogue and AWS Open Data.
- **Basemap** data and **water-body outlines** from [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the ODbL.
- **World Imagery** (basemap and aerial photos) by Esri and its data providers.
- **JRC Global Surface Water** v1.4 (EC JRC / Google; Pekel et al., 2016, *Nature* 540) and **Dynamic World** V1 (Google and World Resources Institute; Brown et al., 2022, *Scientific Data* 9, CC BY 4.0), through Google Earth Engine, in the water atlas.
- **District boundaries** from [geoBoundaries](https://www.geoboundaries.org/) (Bangladesh Bureau of Statistics and OCHA ROAP), CC BY 3.0 IGO.
- **CLIP ViT-B/32** by OpenAI, ONNX conversion by [Xenova](https://huggingface.co/Xenova/clip-vit-base-patch32), run in the browser with [Transformers.js](https://huggingface.co/docs/transformers.js).
- **Icons** by [Lucide](https://lucide.dev/).
- **Fonts** IBM Plex Sans and Hind Siliguri via Google Fonts.

## 25. License

This project was created as a prototype for demonstration and evaluation. All rights reserved by the TerraLink team unless a separate license file is added. Third-party data and services remain subject to their own terms.
