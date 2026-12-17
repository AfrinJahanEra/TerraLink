# TerraLink user flow

Who does what, when, and what each step waits for. It covers the three kinds of people who use TerraLink, plus the things the system does by itself.

This follows the app as it is today (`app/src/store/AppProvider.jsx`, `app/src/domain/access.js`). Steps marked **(planned)** come with the backend in [`server/docs/BACKEND_PLAN.md`](../server/docs/BACKEND_PLAN.md).

---

## 1. The people

| Who | Signs in? | Lands on | In one line |
|---|---|---|---|
| **Resident** (anyone in the public) | No | Explore map / Report a problem | Reports waste at a lake with a photo, and follows what happens to it. |
| **Project manager** | Yes | Community reports | Decides, assigns and approves. Owns lakes, budgets, the team and reports. |
| **Field coordinator** | Yes | My tasks | Does the field work on tasks given to them, records costs, hands in proof. |
| **Admin** **(planned)** | Yes | Team → Accounts | One-time and occasional: decides who can sign in. Does no programme work. |
| **System** (automatic) | n/a | n/a | Checks photos for waste, sends emails, works out lake status and budget totals. |

Two hard rules hold everywhere:

- **Nobody approves their own work.** The coordinator starts and submits a task; only the manager closes it. The manager cannot start or submit field work.
- **A coordinator sees only their own tasks.** That includes the lakes, reports, meetings and expenses attached to them, and nothing else: no budgets, no team list, no other people's work.

---

## 2. The main chain at a glance

These steps are **dependent**: each one waits for the one before it.

```mermaid
flowchart LR
  R1["Resident<br/>reports waste<br/>(RPT-###, Pending)"] --> M1["Manager<br/>starts review<br/>(Under review)"]
  R1 --> M2
  M1 --> M2{"Manager<br/>verifies?"}
  M2 -- "Reject + reason" --> X["Report rejected<br/>(hidden from public map)"]
  M2 -- "Verify + note" --> M3["Manager<br/>creates field task<br/>(TL-###, Open)"]
  M3 --> S1["System emails<br/>coordinator<br/>+ calendar + directions"]
  S1 --> C1["Coordinator<br/>starts work<br/>(In progress)"]
  C1 --> C2["Coordinator<br/>records expenses"]
  C1 --> C3["Coordinator<br/>submits photos + summary<br/>(Awaiting verification)"]
  C3 --> S2["System emails<br/>manager"]
  S2 --> M4{"Manager<br/>reviews"}
  M4 -- "Reject + reason<br/>(until approved)" --> C1
  M4 -- "Approve + outcome" --> D["Task Completed"]
  D -- "outcome = Resolved" --> R2["Report shows<br/>Action taken / resolved<br/>to the resident"]
```

A second chain starts from **satellite images** instead of a resident. It joins the same task loop:

```mermaid
flowchart LR
  M5["Manager<br/>runs satellite comparison"] --> M6["Manager<br/>saves it to the lake<br/>(CMP-###)"]
  M6 --> S3["System<br/>updates lake status"]
  S3 --> M7["Manager<br/>records decision"]
  M7 --> M8["Manager<br/>creates review task"]
  M8 --> C1b["Coordinator<br/>checks the lake on site"]
  C1b --> C2b["Coordinator<br/>submits photo proof<br/>(all after-photos)"]
  C2b --> M10b{"Manager<br/>reviews the proof"}
  M10b -- "Reject + reason" --> C1b
  M10b -- "Approve" --> D2["Task Completed"]
```

A third chain **(planned)** starts from the **satellite waste model**, which looks at every new satellite image by itself:

```mermaid
flowchart LR
  S4["System<br/>scans each new<br/>satellite image"] --> M9a{"Manager<br/>checks the finding"}
  M9a -- "Dismiss + note" --> X2["Nothing else happens"]
  M9a -- "Confirm" --> M9b["Manager<br/>creates a task from it"]
  M9b --> C1c["Coordinator<br/>checks the spot on site"]
  C1c --> C2c["Coordinator<br/>submits photo proof<br/>(all after-photos)"]
  C2c --> M10c{"Manager<br/>reviews the proof"}
  M10c -- "Reject + reason" --> C1c
  M10c -- "Approve" --> D3["Task Completed"]
```

---

## 3. Before anything else: setup

Setup happens once and is then adjusted from time to time. Everything here is **independent** of residents' reports, but some later steps need it done first.

| # | Who | Step | Needed before |
|---|---|---|---|
| S1 | Admin **(planned)** | Sign in with the seeded account. Add each staff email to the team, set their role (manager or coordinator), turn sign-in on, and send an invite or set a password. | Anyone else signing in. |
| S2 | Manager | **Team → Add member.** Name, job title, email, availability and (for field coordinators) max open tasks. **(planned)** They start with sign-in off until the admin turns it on. | Assigning tasks: a task can only go to a field coordinator. |
| S3 | Manager | **Budget → set each lake's budget.** | Budget tracking and overspend warnings for that lake. |
| S4 | Manager | **Sites → Add water body** *(optional)*. Draw the outline on the map and give a name and an optional starting budget. | Reports and satellite runs for that new lake. |

Today there is no admin. A person picks Manager or Coordinator on the sign-in page, and that choice isn't checked. With the backend there is no sign-up at all: only emails the admin has added, with sign-in turned on, can log in.

---

## 4. Resident (no account)

A resident needs only a phone or browser. They never create an account.

| # | When | Step | What they see / what happens |
|---|---|---|---|
| R1 | Any time | **Open Explore.** See the monitored water bodies on real satellite imagery, coloured *Stable*, *Needs attention* or *Not enough data*, with markers for public reports. | Read-only. Reporters show as "Reporter", never by name. Rejected reports are not shown. |
| R2 | When they see waste | **Report a problem.** Pick the lake from the list, tap the map, or press *Use my location*. A pin outside every lake outline is still saved, as a location-only report. | |
| R3 | Right after R2 | **Add 1–3 photos** (JPG, PNG or WebP, up to 10 MB each). | The **system checks each photo for waste** straight away and marks it *Waste NN%* or *No waste*. |
| R4 | After the check | **Fill in the details:** category (filled in as *Waste dumping* when waste is found), the date seen (not in the future), a description of at least 10 characters, and optionally a name and a phone number or email. | The contact details are seen only by the team. |
| R5 | After R3–R4 | **Submit.** | Allowed only if **at least one photo shows waste**. The report gets an ID (`RPT-###`) and status **Pending** ("Waiting"). It is remembered in this browser. |
| R6 | Any time later | **Explore → My reports.** Follow each report on a five-step tracker. | **Submitted** → **Under review** → **Verified** (or *Not confirmed*, with the reviewer's reason) → **Action taken** (a task has been assigned) → **Resolved** (the task was approved as *Resolved*). |

**Depends on:** R6 moves only when the manager acts: review (M2), assign a task (M3), approve the work as *Resolved* (M10).
**Does not depend on anything:** R1 and R2–R5 can happen at any time, any number of times, by anyone.

> **(planned)** Some residents have no smartphone. For them, the manager (acting as the office operator) enters the report on their behalf, and the report is marked as *entered by staff*. A photo is optional then. A report with no photo can't be verified until a field-check task from it is completed. The resident is given the report ID to quote when they call the office.

---

## 5. Project manager

The manager lands on **Community reports**, because that is where new work arrives. Their pages are Community reports, Sites, Satellite comparison, Tasks, Budget, Team, Reports and the Copilot.

### 5a. Dependent steps (each waits for something)

| # | Waits for | Step | Result |
|---|---|---|---|
| M1 | A resident report (R5) | **Open the report** from the *To review* list (pending and under-review reports come first). Read the photos, waste analysis, location, reporter contact and history. | n/a |
| M2 | M1 | Optionally **Start review** (marks it *Under review* while checking). Then **Verify** with a note, or **Reject** with a reason (at least 5 characters). Both can be done straight from *Pending*. A rejected report can be **reopened**. | *Verified* or *Rejected*. A rejected report leaves the public map but stays in the manager's list. The resident sees the new status and note. |
| M3 | M2 = Verified (or in the same step as verifying) | **Assign a task** from the report. The form is prefilled and linked to the report. More than one task can be assigned to a report. Choose a **field coordinator**, a due date, a priority, a cost estimate, and whether to send an email and a calendar invite. | Task `TL-###` is **Open**. The estimate becomes the task's budget. The **system emails the coordinator** with the task, the due date, a calendar invite and map directions. |
| M4 | A lake exists | **Satellite comparison:** pick a lake and two dates in the same season. Real Sentinel-2 images are measured for water inside the outline. Read the areas, the change, the verdict and the data-quality panel. | Nothing is stored yet. |
| M5 | M4 | **Save to site record.** | Comparison `CMP-###` is stored. The **system updates the lake status**: a real decrease → *Needs review*; a reliable no-change → *No change*; unreliable data → no change of status. |
| M5a **(planned)** | The system has scanned a new satellite image of the lake | **Check satellite findings:** from the bell (*Satellite findings to check*) or the lake's waste layer. Each finding shows its type (floating plants, debris; oil is hidden until it has been checked on real lakes), its place, size and confidence. **Confirm** it, or **Dismiss** it with a note. | *Confirmed* or *Dismissed*. The lake's status and the public map do **not** change. |
| M5b **(planned)** | A finding that is new or confirmed | **Create a task from the finding** (a field coordinator, due date, estimate). | Task `TL-###` is **Open**, linked to the finding, and follows the same loop as M3 onwards. |
| M6 | M5 or open reports | **Site review → record a decision:** *Needs review*, *Confirmed for follow-up* or *Inconclusive*, with an explanation. Then optionally **Create review task** or **Schedule field verification visit**. | The decision **overrides** every automatic status for that lake. |
| M7 | A coordinator expense **over the task budget** (C5) | **Budget → Requests:** approve or reject the request. | If approved, the expense counts, the task budget rises by the extra asked for, and the lake budget rises too if it can't cover it. Rejected: the expense doesn't count. |
| M8 | Approved spending passes a lake's budget | n/a | The **system emails the manager** a budget-overrun warning, once, the first time it happens. |
| M9 | Coordinator submits proof (C7) | **Open the task** (the banner says one is waiting). Compare the **before** photo (from the report) with the **after** photos. Optionally run the **AI cleanup check**, which suggests an outcome. | n/a |
| M10 | M9 | **Approve and complete** with an outcome (*Resolved*, *Partly resolved* or *Not resolved*) and a note, **or Reject** it with a reason (required, at least 5 characters). A rejected task goes back to the coordinator, and the loop repeats until the manager approves. | Approve: task **Completed** and closed (no more expenses). If the outcome is *Resolved*, the linked report counts as resolved. Reject: task goes back to **In progress** with the reason. Blocked if the manager submitted the work themselves. |

### 5b. Independent steps (any time, in any order)

| Step | Notes |
|---|---|
| **New task** without a report (from Tasks) | For work found any other way. Same rules as M3. |
| **Change a task's plan:** reassign, move the due date, change the estimate or the notification choices | Reassigning sends the new coordinator the assignment email. |
| **Add budget to a task** directly | Needs no approval and no receipt. |
| **Send a reminder** email to the assignee | Most useful near or past the due date. |
| **Comment** on any task | |
| **Cancel** a task (reason of at least 5 characters) or **reopen** it | Only the manager can do these. |
| **Record an expense** | The manager's own expense is always accepted. |
| **Set or edit a lake budget** | Lowering it below what has been spent triggers the overrun email. |
| **Add or edit team members** | Changing a name updates their tasks. |
| **Schedule a meeting:** pick team members (and any other email address), set the title, date, time, length and agenda, then press **Send** | The manager's own Google sign-in creates the event and its **Google Meet link**. Everyone picked gets the link by email and in their Google Calendar. **(planned)** The backend sends these emails and logs each one. |
| **Reports:** generate the progress report (satellite images, community reports, tasks, costs against plan, limits, sources), **download the PDF**, **send it** by email | Records whatever exists at that moment. |
| **Ask the Copilot** (Bangla or English) about lakes, reports, tasks and costs | Answers come with source chips. |
| **Reset sample data** | Demo only. |

---

## 6. Field coordinator

The coordinator lands on **My tasks**. They see only tasks given to them. Their pages are My tasks, Map (their lakes, with directions), the Copilot and Settings.

| # | Waits for | Step | Result |
|---|---|---|---|
| C0 | Manager assigns a task (M3, M6 or a new task) | **Gets the email** "New task: … due …" with a calendar invite and directions. | n/a |
| C1 | C0 | **Sign in → My tasks.** Open the task: what to do, where, the before photo, the due date and the budget left. | n/a |
| C2 | C1 | **Map:** see their lakes and get directions from where they are. | n/a |
| C3 | Task is *Open* | **Start work.** | **In progress**. |
| C4 | Task is *In progress* | **Mark blocked**, with a reason of at least 5 characters, and later **Resume**. | **Blocked**, then back to **In progress**. The manager sees the reason. |
| C5 | Task is not closed | **Add expense** (amount, category, date, receipt). | **Within the budget left:** accepted at once and counted. **Over it:** the coordinator must ask for extra money (at least the shortfall, with a reason), and the expense waits for the manager (M7). |
| C6 | Any time on own task | **Add a comment or inspection note.** | n/a |
| C7 | Task is *In progress* | **Submit photo proof:** all the after-photos (1–3, each must upload; a photo where the AI still sees waste can't be sent), a summary of at least 10 characters and the day the work was done. Each resubmission needs new photos. | **Awaiting verification**. The **system emails the manager**. The coordinator can't close the task. |
| C8 | Manager rejects it (M10) | Read the manager's reason (on the bell; **(planned)** also by email), do the extra work, then **submit again** (C7). | Back to **Awaiting verification**. |
| C9 | Manager approves (M10) | n/a | Task **Completed**. No more expenses can be added. |
| C10 | Any time | **Ask the Copilot** about their tasks. | It won't give budget figures. |

---

## 7. Admin **(planned)**

| # | When | Step |
|---|---|---|
| A1 | Day zero | Sign in with the seeded local account (`user123@iut-dhaka.edu`, local/demo only; replaced before going live). |
| A2 | When someone joins | Add their email to the team, set their role, turn sign-in on, and send an invite or set a password. |
| A3 | When someone leaves | Turn sign-in off or deactivate them. Their past work stays on record. The last admin can't be removed. A coordinator with open tasks can't be removed until the manager reassigns those tasks, because only the assignee can move a task. |
| A4 | Any time | Reset a password or resend an invite. Every change is logged. |

---

## 8. What the system does by itself

| Trigger | Automatic action | Who is told |
|---|---|---|
| A resident adds a photo | Waste check on the photo; submission blocked unless at least one photo shows waste | Resident (on screen) |
| A task is assigned or reassigned | Assignment email with a calendar invite and directions | Coordinator |
| A coordinator submits proof | Completion notice | Manager |
| Approved spending first passes a lake's budget | Overspend warning | Manager |
| Manager rejects work **(planned)** | Email with the manager's reason | Coordinator |
| Manager decides a money request **(planned)** | Bell notice and email | Coordinator who asked |
| An expense within the task budget | Accepted at once, no approval needed | n/a |
| A comparison is saved | Lake status recomputed | Everyone who views the lake |
| A new satellite image of a lake is measured **(planned)** | Scans it for floating waste; anything found becomes a finding for the manager | Manager (bell) |
| A task is assigned from a report | The report shows *Action taken* | Resident (My reports) |
| A task is approved as *Resolved* | Its report counts as resolved; the lake's open-report count drops | Resident (My reports), public map |
| A report, task or expense changes | Notification bell for staff; every email is logged in communication history | Manager / coordinator |

**How a lake's status is decided** (the first rule that applies wins):

1. The manager's decision.
2. Otherwise, the latest saved satellite comparison.
3. Otherwise, any open community report → *Reported issue*.
4. Otherwise, the lake's starting status.

**(planned)** A decision covers the comparison it was made on. A newer comparison showing a real decrease (for example from the monthly check) puts the lake back to *Needs review*.

---

## 9. Status lifecycles

```mermaid
stateDiagram-v2
  direction LR
  state "Community report" as R {
    [*] --> Pending: resident submits
    Pending --> UnderReview: manager starts review
    Pending --> Verified: manager verifies
    Pending --> Rejected: manager rejects (reason)
    UnderReview --> Verified: manager verifies
    UnderReview --> Rejected: manager rejects (reason)
    Rejected --> UnderReview: manager reopens
    Verified --> ActionTaken: task assigned
    ActionTaken --> Resolved: task approved as Resolved
  }
```

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Open: manager creates
  Open --> InProgress: coordinator starts
  InProgress --> Blocked: coordinator (reason)
  Blocked --> InProgress: coordinator resumes
  InProgress --> AwaitingVerification: coordinator submits proof
  AwaitingVerification --> InProgress: manager rejects (reason), until approved
  AwaitingVerification --> Completed: manager approves (outcome)
  Open --> Cancelled: manager (reason)
  InProgress --> Cancelled: manager (reason)
  Blocked --> Cancelled: manager (reason)
  Cancelled --> Open: manager reopens
```

**Satellite finding (planned):** the system creates it as *New* → manager → *Confirmed* or *Dismissed* (a note is required to dismiss). A new or confirmed finding can have a task. A finding never changes a lake's status or a report by itself.

**Expense:** within the task budget → *Approved* automatically. Over it, with a request for extra money → *Pending* → manager → *Approved* or *Rejected*. Entered by the manager → *Approved*.

---

## 10. Example week: one report from start to finish

| Day | Who | What |
|---|---|---|
| Mon 09:10 | Resident | Sees rubbish on the Dhanmondi Lake bank, takes two photos, reports it. Photo check: *Waste 87%*. Gets **RPT-004, Pending**. |
| Mon 09:10 | System | Dhanmondi Lake now shows *Needs attention* on the public map (open report). |
| Mon 11:30 | Manager | Opens RPT-004 → *Start review* → *Verify* ("Plastic and household waste on the west bank"). |
| Mon 11:35 | Manager | *Create field task* → Rahim Uddin, due Thursday, priority High, estimate ৳3,000. |
| Mon 11:35 | System | Emails Rahim the task, a calendar invite and directions. |
| Mon 14:00 | Resident | *My reports* shows **Action taken** (verified, with a task assigned) and the manager's note. |
| Tue 08:00 | Coordinator | Opens the Map for directions, then **Start work**. |
| Tue 12:00 | Coordinator | Adds a ৳1,800 labour expense → accepted automatically (within ৳3,000). |
| Tue 16:00 | Coordinator | Adds a ৳2,000 disposal expense → ৳800 over; asks for ৳800 extra ("second truck needed") → *Pending*. |
| Tue 17:00 | Manager | *Budget → Requests* → approves. Task budget becomes ৳3,800. |
| Wed 10:00 | Coordinator | **Submit completion evidence** (3 after-photos, summary) → *Awaiting verification*. |
| Wed 10:00 | System | Emails the manager. |
| Wed 15:00 | Manager | Compares before and after. The AI cleanup check suggests *partly cleared*. **Rejects** it with a reason ("north corner still has bags"). |
| Thu 09:00 | Coordinator | Clears the corner, **resubmits**. |
| Thu 11:00 | Manager | **Approve and complete**, outcome **Resolved**. |
| Thu 11:00 | System | RPT-004 counts as resolved. Dhanmondi Lake goes back to its satellite or base status. |
| Thu 12:00 | Resident | *My reports* shows **Resolved**. |
| Fri | Manager | Generates the monthly progress report, downloads the PDF and sends it to the funder. |

Things that happened alongside without waiting on this chain: the manager ran a satellite comparison for Hatirjheel (Tue), scheduled a team meeting (Wed), and asked the Copilot in Bangla which reports were still unverified (Thu).

---

## 11. Dependency table

| Event | Who | Needs first | Unlocks |
|---|---|---|---|
| Account set up | Admin **(planned)** | n/a | Staff sign-in |
| Coordinator added to team | Manager | n/a | Tasks can be assigned to them |
| Lake budget set | Manager | n/a | Budget tracking and overspend warning |
| Report submitted | Resident | A photo showing waste | Manager review |
| Report verified | Manager | Report submitted | Field task from the report |
| Comparison saved | Manager | Lake outline + clear images | Automatic lake status, decision |
| Satellite scan **(planned)** | System | A new satellite image of the lake | Findings for the manager |
| Finding checked **(planned)** | Manager | A new finding | A task from a confirmed finding |
| Decision recorded | Manager | n/a (usually after a comparison or reports) | Review task or verification visit |
| Task created | Manager | A field coordinator on the team | Assignment email; coordinator can work |
| Work started | Coordinator | Task assigned to them, *Open* | Blocking, submitting |
| Expense over budget | Coordinator | Task not closed; request for extra money | Manager approval |
| Proof submitted | Coordinator | Task *In progress* | Manager review |
| Task approved | Manager | Proof submitted by someone else | Report resolved (if outcome *Resolved*); task closed |
| Progress report sent | Manager | n/a (reports whatever exists) | n/a |
