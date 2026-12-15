"""The demo seed (supabase/seed.sql) as it ran when the test database was built."""

import json
from pathlib import Path

from tests.js_oracle import needs_node, pilot_sites

SEED_FILE = Path(__file__).resolve().parents[2] / "supabase" / "seed.sql"
SEED_EMAIL = "user123@iut-dhaka.edu"
SEED_ID = "00000000-0000-4000-8000-0000000000a1"


async def test_the_seeded_admin_is_on_the_team_and_may_sign_in(db):
    row = await db.fetchrow("select * from team_members where email = $1", SEED_EMAIL)
    assert str(row["id"]) == SEED_ID and str(row["auth_user_id"]) == SEED_ID
    assert row["app_role"] == "admin" and row["can_sign_in"] is True and row["deactivated_at"] is None


async def test_the_seeded_login_is_a_bcrypt_hash_of_the_demo_password(db):
    check = "select encrypted_password = extensions.crypt($2, encrypted_password) from auth.users where email = $1"
    assert await db.fetchval(check, SEED_EMAIL, "123") is True
    assert await db.fetchval(check, SEED_EMAIL, "wrong") is False
    stored = await db.fetchval("select encrypted_password from auth.users where email = $1", SEED_EMAIL)
    assert stored.startswith("$2") and "123" not in stored


async def test_the_login_has_the_identity_row_supabase_expects(db):
    row = await db.fetchrow(
        "select provider, provider_id, identity_data from auth.identities where user_id = $1::uuid", SEED_ID
    )
    assert row["provider"] == "email" and row["provider_id"] == SEED_ID


async def test_the_seeded_admin_gets_through_the_api(api):
    from uuid import UUID

    response = await api.client.get("/api/v1/me", headers=api.headers(UUID(SEED_ID)))
    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert response.json()["permissions"] == [
        "accounts.manage",
        "assistant.use",
        "atlas.view",
        "certificates.issue",
        "docs.manage",
        "documents.manage",
        "team.manage",
        "team.view",
        "volunteer.review",
        "volunteer.view",
    ]


async def test_the_seed_is_safe_to_run_twice(db):
    await db.execute(SEED_FILE.read_text())
    assert await db.fetchval("select count(*) from team_members where email = $1", SEED_EMAIL) == 1
    assert await db.fetchval("select count(*) from auth.users where email = $1", SEED_EMAIL) == 1


def closed(ring):
    """A [lat, lon] ring as GeoJSON stores it: [lon, lat], ending where it starts."""
    points = [[lon, lat] for lat, lon in ring]
    return points if points[0] == points[-1] else [*points, points[0]]


@needs_node
async def test_the_five_pilot_lakes_are_seeded_as_the_app_draws_them(db):
    for lake in pilot_sites():
        row = await db.fetchrow(
            """select *, st_asgeojson(boundary, 6) as outline, st_isvalid(boundary) as valid,
                      st_y(center) as lat, st_x(center) as lon from sites where id = $1""",
            lake["id"],
        )
        assert row is not None, f"{lake['id']} is not in the seed"
        assert (row["name"], row["location"], row["type"]) == (lake["name"], lake["location"], "lake")
        assert (row["base_status"], row["review_note"]) == (lake["status"], lake["reviewNote"])
        assert row["boundary_source"] == lake["boundarySource"] and not row["is_custom"]
        assert float(row["area_ha"]) == lake["areaHa"] and [row["lat"], row["lon"]] == lake["center"]
        assert json.loads(row["bbox"]) == lake["bbox"] and json.loads(row["image_box"]) == lake["imageBox"]
        rings = [closed(ring) for ring in [lake["outline"], *lake["holes"]]]
        assert row["valid"] and json.loads(row["outline"])["coordinates"] == rings
