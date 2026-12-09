# Phase 0: decisions, accounts and a working local setup

Phase 0 of [BACKEND_PLAN.md](BACKEND_PLAN.md) has two kinds of work. Part A is code and config that live in the repo
and can be tested on a laptop. Part B needs a person to sign up for a service, so it is a checklist.

## Part A: in the repo

| Step | What it adds | Unblocks |
|---|---|---|
| 0.1 | This checklist | |
| 0.2 | Every backend setting in `server/.env.example`, and git ignores `server/models/` | P1 settings |
| 0.3 | `ml/fetch_models.py`: put the model weights in `server/models/` and check their checksums. It reads a plain downloaded folder, a training checkout or the Hugging Face repo | B1, P3 |
| 0.4 | The satellite waste model contract, as a doc and as code, tested against the real ONNX file | B3, P6 |
| 0.5 | Local Supabase config: Postgres with PostGIS, Auth with sign-ups off, two private storage buckets | P1 |
| 0.6 | `server/scripts/doctor.py`: one command that says what is ready and what is missing | all |
| 0.7 | `server/Makefile` shortcuts, `server/scripts/check_migrations.sh`, and how to test this phase (below) | |

## Part B: accounts and decisions (a person does these)

| # | Blocker | Needed for | Who | Done when |
|---|---|---|---|---|
| B5 | Docker Desktop and the Supabase CLI on the machine that runs the stack. No cloud host and no hosted Supabase project: everything but the frontend runs in Docker on our own machine | P1 | Team lead | `make doctor PHASE=1` passes |
| B1 | Upload the model weights to the private Hugging Face repo | P3 on the server | ML owner | `python3 ml/publish_models.py ...` prints `Published <repo>@v1` |
| B2 | Earth Engine: **registered** (noncommercial). Still to do: note the Cloud project ID, create a service account registered for Earth Engine, download its JSON key | P5b | Team lead | `GEE_PROJECT` and `GEE_SERVICE_ACCOUNT_JSON` are set (the key file stays out of git) |
| B3 | Satellite waste model contract | P6 | Both sessions | **Done.** Step 0.4 is the contract, and TerraLink is non-commercial, which the `nvidia/mit-b0` licence allows |
| B4 | Which official guides the assistant may quote, their redistribution rights, an Anthropic API key | P7 | Product owner | Guide list agreed and `ANTHROPIC_API_KEY` is set |
| B6 | Real staff email addresses for sign-in invites | P2b go-live | Product owner | List handed to the team lead |

The decisions in BACKEND_PLAN.md (hosting, phone model, water measurement, roles, assistant model) are already made.

**Decided since the first version of this page:** everything runs in Docker on one machine of ours, and the model weights live there in `server/models`. For now the demonstration is completely local, frontend included, so there is no Vercel, tunnel or domain to set up yet. When the app goes public, the Vercel pages will need a tunnel to the API (BACKEND_PLAN.md §1b). The Earth Engine project ID will be added later, and nothing before Phase 5b needs it.

## How to test Phase 0 locally

You need Python 3.12 and Docker Desktop (running). Everything below runs from the `server/` folder. The weights are
git-ignored, so they come from the `models/` folder you downloaded into the project root: here,
`/Users/nayburrahman/TerraLink/models`. Use your own path if it differs. The folder may hold more models than the backend
uses (it has three YOLO variants); extra ones are ignored.

**1. A Python environment** (uv shown; `python3 -m venv .venv && source .venv/bin/activate` works too):

```bash
cd server
uv venv && source .venv/bin/activate
uv pip install pytest numpy onnxruntime
```

**2. See what is missing.** Before the weights are copied, the doctor should fail on exactly one line:

```bash
python3 scripts/doctor.py
```

Expect `[MISSING] Model weights v1` and the fix command under it, and "1 thing(s) to sort out before Phase 0 is ready".

**3. Fetch the weights** (3 files, about 230 MB; checksums are verified):

```bash
make models FOLDER=/Users/nayburrahman/TerraLink/models
```

Expect `fetched` three times. Run it again: it says `kept ... (already correct)` and copies nothing.

**4. The doctor again:**

```bash
make doctor
```

Expect "Phase 0 is ready on this machine." The Phase 1 and later lines say `later`: those are Part B items, not failures.
`make doctor PHASE=1` shows what Phase 1 will ask for (Supabase CLI and keys), and fails until you have them.

**5. The tests** (41, including the real SegFormer and U-Net files scoring a tile):

```bash
make test
```

If you skipped step 3, the two model tests are skipped with a hint instead of failing.

**6. The database migration** (needs only Docker; the first run downloads the PostGIS image, about 400 MB):

```bash
make check-migrations
```

Expect `migration 20260101000000_extensions.sql`, then "OK: 1 migration(s) and the seed applied; PostGIS 3.4 ...".
No container is left behind (`docker ps -a` shows none named `terralink-migration-check-*`).

**7. The real local Supabase stack.** This is the database for the project, and the part I could not run, because the
Supabase CLI is not installed on the machine I worked on. It checks `config.toml` against the CLI itself.

```bash
brew install supabase/tap/supabase
make db-up
```

Expect Studio at http://127.0.0.1:54323 and a printed API URL, `anon key` and `service_role key`. Then in Studio:

- Authentication > Providers > Email: sign-ups are disabled.
- Storage: two private buckets, `media` and `documents`.
- Database > Extensions: `postgis` is enabled.

Copy the URL and keys into `server/.env` (`cp .env.example .env` first), and `make doctor PHASE=1` goes green. Stop it with `make db-down`.

## Not covered by these tests

Part B in the table above. A test cannot sign up for Supabase, Earth Engine or Hugging Face. The upload of the weights
(`ml/publish_models.py`) also still has to be run by someone holding the token; once it has, `python3 ../ml/fetch_models.py --from-hf <owner>/terralink-models` replaces step 3.
