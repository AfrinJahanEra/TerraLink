# Volunteers

People who want to work for the lakes can sign up, say where they can work, and ask the admin to add them. The project
manager then assigns approved volunteers to lakes they marked, and the admin issues certificates for the work they
contributed to. Volunteers need the TerraLink server: there are no demo volunteers.

## The journey

1. **Sign up** (`/volunteer/signup`). Name, email, password, and agreement to the terms. This only makes an account and an
   empty form; nobody is added to the system yet.
2. **Fill the form** (`/volunteer`). Phone, district and area where they live, whether they have volunteered before (and
   what, if so; "no" is a valid answer), and the lakes they are **available** or **interested** to work at. It saves,
   can be edited at any time, and lakes can be added or removed at any time, also after approval.
3. **Send the request.** The button asks them to finish the form first and lists what is missing; the server refuses an
   incomplete form too (`422 profile_incomplete`, with `missing`). The request keeps the form as it was when sent, so a
   later edit never changes what the admin reviewed.
4. **The admin decides** (`/volunteers`, Requests). Approve, or reject with a note the volunteer reads. A rejected
   volunteer can edit the form and send it again; each request is kept with its answer. The admin can also pause and restore
   a volunteer.
5. **The project manager assigns** (`/volunteers`). For a lake, the manager sees approved volunteers who marked it,
   *available* ones first, and can assign one, optionally to a task at that lake. Only a lake the volunteer marked can be
   chosen, and only an approved volunteer.
6. **The volunteer answers** (`/volunteer/assignments`): accept or decline.
7. **The manager confirms the work.** *Contributed* or *Did not contribute*. Only a contribution counts.
8. **Certificates.** Each contribution makes a *Certificate of Contribution* at that lake; the 5th, 10th and 25th also make
   a milestone certificate. (The 1st is not a milestone: it already has its own certificate.) They wait for the admin
   (Certificates tab), who issues them. An issued certificate has a code, an email goes to the volunteer, the volunteer
   downloads a PDF, and anyone can check the code at `/verify/<code>`, which shows only the name and what it is for.

## Who can do what

| | Volunteer | Admin | Project manager | Field coordinator |
|---|---|---|---|---|
| Own form, lakes, request, assignments, certificates | yes | | | |
| Review requests, pause or restore, issue certificates | | yes | | |
| See approved volunteers and where they can work | | yes | yes | |
| Assign, confirm work, cancel | | | yes | |
| Water atlas | yes | yes | yes | yes |

The permissions are `volunteer.profile`, `volunteer.review`, `volunteer.view`, `volunteer.assign` and `certificates.issue`,
in `access.js` and `permissions.py` (a test fails if the two differ). A volunteer reaches nothing of the staff workspace:
every staff address sends them back to `/volunteer`.

## Data (`20260101001700_volunteers.sql`)

- `team_members` gets the role `volunteer` and the job title `Volunteer`; a rule keeps the two together. Sign-in, pause
  and the account history work as for everyone else.
- `volunteer_profiles` (the form and its status), `volunteer_sites` (lakes and kind), `volunteer_requests` (each request
  with its snapshot and answer), `volunteer_assignments`, `certificates`.
- Volunteers are left out of the team roster, the accounts list and the workspace, so they never appear in the Team page,
  the "send report" list, the meeting picker or task assignees. The admin's Copilot can see them (the admin sees every member).

## API

| Who | Endpoints |
|---|---|
| Anyone | `POST /public/volunteers/signup` (rate limited, Turnstile), `GET /public/certificates/{code}` |
| Volunteer | `GET/PATCH /me/volunteer`, `PUT /me/volunteer/sites`, `POST /me/volunteer/request`, `GET /me/volunteer/assignments`, `POST …/assignments/{id}/respond`, `GET /me/volunteer/certificates` |
| Admin | `GET /admin/volunteers?status=`, `GET /admin/volunteers/{id}`, `POST …/{id}/review` (approve, reject, suspend, reinstate), `GET /admin/certificates?status=`, `POST /admin/certificates/{id}/issue` |
| Manager | `GET /sites/{id}/volunteers`, `GET/POST /volunteer-assignments`, `POST …/{id}/complete`, `POST …/{id}/cancel` |

Emails (through the existing job queue): to every admin on a new request, to the volunteer on the answer, on an
assignment, and when a certificate is issued.

## Known limits

- **Sign-up does not verify the email address.** The account is confirmed at once, so a person could sign up with an
  address that is not theirs. It can do nothing until the admin approves it, and sign-up is rate limited and (when
  `TURNSTILE_SECRET` is set) checked by Turnstile. Sending a confirmation link is the next step before this goes public.
- The admin sees volunteers on the **Volunteers** page, not as a tab of the Team page.
- Milestones (5, 10, 25) are the constant `MILESTONES` in `app/services/volunteers.py` and `domain/volunteer.js`.
- A certificate is made when the manager confirms the work, but it needs the admin to issue it; there is no automatic issue.
