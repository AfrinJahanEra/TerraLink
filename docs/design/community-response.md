# Community Response and the Response Board

| | |
| --- | --- |
| **Status** | Draft for review |
| **Area** | Community reports, tasks, public pages |
| **Replaces** | The authority-based "Who responds" board (`/responses`, `features/accountability`) |
| **Builds on** | Report review, tasks and evidence, AI cleanup check, tracking links, WhatsApp updates |

## 1. Summary

Today only the TerraLink team can act on a resident's report. Most problems at Bangladesh's lakes, however, could be fixed by
anyone willing: a city corporation, an NGO, a university club, a company's CSR team, or a single volunteer
(স্বেচ্ছাসেবী). This design opens the response to all of them.

Any person or group can offer to fix a verified problem. A manager confirms the offer, the responder does the work and
uploads before-and-after photos through a private link, and the fix counts only after the AI cleanup check and a
manager's approval. The public **Response Board** shows two things: problems still **waiting for help**, and **who has
helped**, credited to whoever actually did the work.

## 2. Goals and non-goals

**Goals**

1. Let anyone respond to a verified problem without creating an account.
2. Credit every fix to the responder who carried it out, on evidence, never on a claim alone.
3. Make unattended problems visible, so they attract help instead of ageing silently.
4. Recognise responders publicly, with their consent, to keep them coming back.
5. Keep the reporter and responders' personal details private.

**Non-goals**

- Payments, donations or rewards to responders (a separate "sponsor a lake" design covers pledges).
- Ranking or shaming government bodies. Every responder type is shown the same way.
- Letting volunteers act on encroachment or pollution reports (see §8.3).
- Native mobile apps. All flows work in the phone browser.

## 3. Roles and terms

| Term | Meaning |
| --- | --- |
| **Report** | A resident's report of a problem at a lake. Unchanged. |
| **Responder** | A person or group that fixes problems. Types: `government`, `organisation`, `volunteer_group`, `individual`, `terralink_team`. |
| **Offer** | A responder's request to take on one report. Needs a manager's decision. |
| **Response** | An accepted offer: a task assigned to a responder, with its evidence and outcome. Implemented as a task (§6). |
| **Fixed** | A response whose cleanup was approved with the outcome *resolved*. |
| **Waiting for help** | A verified report with no open response. |

| Role | Can do |
| --- | --- |
| Visitor or resident | See the board, offer help, follow their own response by its private link. |
| Responder | Everything a visitor can, plus upload evidence for their own response through its link. |
| Manager | Accept or decline offers, approve or return evidence, edit responder details, hide a responder from the board. |
| Field coordinator | As today; counted as the TerraLink team responder. |

## 4. User journeys

### 4.1 A volunteer offers help

1. On **Explore** or the board's *Waiting for help* list, a verified report shows **I'll help fix this**.
2. The form asks for:
   - who is helping: myself, or a group (with its name);
   - the type of group (organisation, volunteer group, government body, company);
   - a phone number, for coordination only;
   - when they plan to go (a date);
   - **Show our name on the Response Board** (unticked by default);
   - agreement to the safety note (§8.3).
3. After sending, they see *Thank you. A manager will confirm within 2 days.* and get a private link, by WhatsApp and on screen.
4. When the offer is accepted, the link opens their response: the place, a map with directions, the reporter's photo,
   what to bring, and **Upload before and after photos**.
5. After the upload, the AI check shows its result. The manager approves it or returns it with a reason.
6. Once approved, the response shows **Fixed**, the responder appears on the board (if they agreed), and the reporter
   gets the WhatsApp "fixed" update.

### 4.2 A manager handles offers

1. A new **Offers** list on the Reports page shows each offer: report, responder, planned date, and earlier record
   (for example *3 fixed, 0 returned*).
2. **Accept** creates the response (a task assigned to that responder) and closes other pending offers for the same
   report with a polite message. **Decline** needs a short reason, which is sent to the responder.
3. Evidence review is the existing task review, so the same screen, AI check and rules apply.

### 4.3 A public visitor reads the board

They see the total fixed and waiting for help, the *Waiting for help* list (oldest first), and *Who has helped*,
filterable by responder type.

## 5. Response lifecycle

```
            offer sent
                │
                ▼
   ┌──────── Offered ────────┐
   │ declined     │ accepted │ withdrawn by responder
   ▼              ▼          ▼
Declined     In progress   Withdrawn
                │   ▲
     evidence   │   │ returned with a reason
     uploaded   ▼   │
            Submitted ──── approved ───► Fixed | Partly fixed | Not fixed
                │
                └── no evidence 14 days after the planned date ──► Lapsed (report goes back to Waiting for help)
```

| Transition | By | Rule |
| --- | --- | --- |
| Offered → In progress | Manager | Report must be verified, have no other open response, and its category must allow volunteers. |
| Offered → Declined | Manager | Reason of at least 5 characters, sent to the responder. |
| Offered or In progress → Withdrawn | Responder | Through their link. The report returns to *Waiting for help*. |
| In progress → Submitted | Responder | At least one before and one after photo; photos pass the existing upload checks. |
| Submitted → Fixed, Partly fixed or Not fixed | Manager | Existing completion review. Nobody approves their own work. |
| Submitted → In progress | Manager | Returned with a reason. |
| In progress → Lapsed | System | 14 days after the planned date with no evidence. |

## 6. Data model

A response is a task. This reuses the task's evidence, AI check, review, history, budget and notifications instead of a
parallel workflow. Three changes are needed.

**`responders`** (new)

| Column | Type | Notes |
| --- | --- | --- |
| `id` | uuid | |
| `type` | text | `government`, `organisation`, `volunteer_group`, `individual`, `terralink_team` |
| `display_name` | text | Shown publicly only if `show_publicly` |
| `show_publicly` | boolean | Default false |
| `contact_phone` | text | Private; never returned by public endpoints |
| `verified` | boolean | Set by a manager for known organisations; shows a check mark |
| `created_at` | timestamptz | |

**`response_offers`** (new): `id`, `report_id`, `responder_id`, `planned_date`, `status` (`offered`, `accepted`,
`declined`, `withdrawn`), `decided_by`, `decision_note`, `access_token_hash`, `created_at`, `decided_at`.

**`tasks`** (changed): add `responder_id` (nullable, references `responders`). Existing tasks belong to the TerraLink team
responder. A task created from an accepted offer carries the offer's responder and token.

The private link carries a random token. Only its hash is stored, exactly like the reporter's tracking token today.

## 7. API

| Method and path | Access | Purpose |
| --- | --- | --- |
| `POST /public/reports/{id}/offers` | Public, rate-limited, Turnstile | Offer help. Returns the private link once. |
| `GET /public/responses/{token}` | Token | The responder's view of their offer or response. |
| `POST /public/responses/{token}/photos` | Token, rate-limited | Upload before or after photos (existing photo pipeline and AI check). |
| `POST /public/responses/{token}/submit` | Token | Send the evidence for review. |
| `POST /public/responses/{token}/withdraw` | Token | Withdraw. |
| `GET /offers` | `community.review` | Offers awaiting a decision. |
| `POST /offers/{id}/decision` | `community.review` | Accept (creates the task) or decline with a reason. |
| `GET /public/response-board` | Public, rate-limited | The board (§9). Replaces the authority version. |

Public endpoints never return phone numbers, reporter details or the names of responders who did not agree to be shown.

## 8. Trust, safety and privacy

### 8.1 Trust

- A claim earns nothing. Only an approved fix counts on the board.
- One open response per report. Competing offers wait until the first one is declined, withdrawn or lapses.
- The AI cleanup check compares the before and after photos and is shown to the manager, who decides (*AI suggests,
  manager decides*, as today).
- Responders with returned or lapsed responses show that record to the manager when they offer again.

### 8.2 Abuse

- Offers and uploads are rate-limited per IP and protected by Turnstile, like report submission.
- A manager can hide a responder from the board and decline their future offers.

### 8.3 Safety

- Volunteers may take only **waste dumping** and **other** reports. Encroachment and water pollution stay with the
  TerraLink team and authorities, because they can involve confrontation or health risks.
- The offer form requires agreeing to a short safety note: work in daylight, in pairs, with gloves; do not enter the
  water; do not confront anyone; call the manager if unsure. TerraLink does not employ volunteers and accepts no
  liability for their work; the note says so plainly.

### 8.4 Privacy

- Data minimisation: a name (or group name) and one phone number. No email, no ID.
- Phone numbers are used only for coordination and are deleted 90 days after the response closes.
- Individuals are anonymous on the board unless they opt in. Groups choose too.
- Consent text, shown on the form: *We use your phone number only to coordinate this cleanup and delete it 90 days after
  it is closed. Your name is shown publicly only if you tick the box.*

## 9. The Response Board

### 9.1 Layout

1. **Headline figures:** fixed this month, fixed in total, waiting for help, median days from verification to fix.
2. **Waiting for help:** verified reports with no open response, oldest first: lake, type of problem, days waiting and
   **I'll help**. Reports in categories closed to volunteers show *Handled by the TerraLink team* instead of the button.
3. **Who has helped:** one row per responder shown publicly, plus one combined row *Volunteers (private)*. Filter chips:
   All, Government, Organisations, Volunteers, TerraLink team. Each row shows fixed, in progress, median days to fix
   and the lakes helped. Sorted by fixed, most first.

### 9.2 Metric definitions

| Metric | Definition |
| --- | --- |
| Fixed | Responses approved with the outcome *resolved*. Partly fixed is shown separately, not counted as fixed. |
| Median days to fix | Median of (approval time − report verification time) over fixed responses. Shown only from 3 fixed responses. |
| Days waiting | Today − verification time, for reports with no open response. |
| In progress | Responses accepted and not yet approved, withdrawn or lapsed. |

### 9.3 What it does not show

Reporter details, responder phone numbers, the names of responders who did not opt in, declined offers, and rejected
reports.

## 10. Notifications

All use the existing WhatsApp click-to-chat drafts or email, sent by a manager. Nothing is sent automatically to phones.

| Event | To | Message |
| --- | --- | --- |
| Offer received | Responder | Thank you, and the private link |
| Offer accepted or declined | Responder | The decision and, when accepted, the plan |
| Evidence returned | Responder | The reason and the link |
| Fixed | Responder and reporter | Thank you, with the before and after photos |

## 11. Accessibility and language

- Bangla first on the public flow (offer form, responder link, board), with English alongside.
- Phone-first layout, 44 px touch targets, works on slow connections (photos are resized before upload).
- Figures on the board always have text labels; colour is never the only signal.

## 12. Measuring success

| Measure | Target after 3 months |
| --- | --- |
| Share of verified reports with a response within 7 days | 60% |
| Median days from verification to fix | Under 14 |
| Responses by non-TerraLink responders | 30% of fixes |
| Responders who help more than once | 40% |
| Approved fixes later found re-dumped within 30 days | Tracked, no target yet |

## 13. Delivery plan

| Phase | Scope | Size |
| --- | --- | --- |
| 1 | `responders`, `tasks.responder_id`, board grouped by responder with *Waiting for help*. Staff record outside responders by hand. | S |
| 2 | Public offer form, manager Offers list, accept and decline. | M |
| 3 | Private responder link with evidence upload, withdraw and lapse. | M |
| 4 | Bangla strings, notification drafts, data-retention job. | S |

Phase 1 alone already delivers the redesigned board, and is a safe first demo.

## 14. Migration

- The authority-based board's calculation and page are reused: grouping changes from lake authority to responder, and
  the *Waiting for help* list is added.
- `sites.authority` stays as optional information on the lake page, but leaves the board.
- Existing tasks are attached to the *TerraLink team* responder in a migration.

## 15. Decisions needed

| Question | Recommendation |
| --- | --- |
| Do responders need an account? | No. A private link, like the reporter's tracking link. |
| Are individual names shown? | Only if they opt in. |
| May volunteers take every category? | No. Waste dumping and other only (§8.3). |
| Who approves fixes by outside responders? | The manager, through the existing completion review. |
| How long before an accepted response lapses? | 14 days after the planned date. |
