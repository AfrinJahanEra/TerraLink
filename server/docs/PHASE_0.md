# Phase 0: decisions, accounts and a working local setup

Phase 0 of [BACKEND_PLAN.md](BACKEND_PLAN.md) has two kinds of work. Part A is code and config that live in the repo
and can be tested on a laptop. Part B needs a person to sign up for a service, so it is a checklist.

## Part A: in the repo

| Step | What it adds | Unblocks |
|---|---|---|
| 0.1 | This checklist | |
| 0.2 | Every backend setting in `server/.env.example`, and git ignores `server/models/` | P1 settings |
| 0.3 | `ml/fetch_models.py`: put the model weights in `server/models/` and check their checksums | B1, P3 |
| 0.4 | The satellite waste model contract, as a doc and as code, tested against the real ONNX file | B3, P6 |
| 0.5 | Local Supabase config: Postgres with PostGIS, Auth with sign-ups off, two private storage buckets | P1 |
| 0.6 | `server/scripts/doctor.py`: one command that says what is ready and what is missing | all |
| 0.7 | `server/Makefile` shortcuts, and how to test this phase (below) | |

## Part B: accounts and decisions (a person does these)

| # | Blocker | Needed for | Who | Done when |
|---|---|---|---|---|
| B5 | Supabase project (turn PostGIS on) and a container host account | P1 go-live | Team lead | `SUPABASE_URL` and the keys are in `server/.env` |
| B1 | Upload the model weights to the private Hugging Face repo | P3 on the server | ML owner | `python3 ml/publish_models.py ...` prints `Published <repo>@v1` |
| B2 | Google Earth Engine noncommercial project and a service-account key | P5b | Team lead (approval takes days to weeks, start now) | `GEE_PROJECT` and `GEE_SERVICE_ACCOUNT_JSON` are set |
| B3 | Satellite waste model contract | P6 | Both sessions | Step 0.4 is merged. Still to confirm: licence of the `nvidia/mit-b0` encoder, which is non-commercial |
| B4 | Which official guides the assistant may quote, their redistribution rights, an Anthropic API key | P7 | Product owner | Guide list agreed and `ANTHROPIC_API_KEY` is set |
| B6 | Real staff email addresses for sign-in invites | P2b go-live | Product owner | List handed to the team lead |

The decisions in BACKEND_PLAN.md (hosting, phone model, water measurement, roles, assistant model) are already made.
