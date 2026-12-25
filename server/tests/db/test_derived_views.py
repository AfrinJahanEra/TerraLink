"""v_tasks, v_reports, v_sites and v_site_budgets against the frontend's own deriveWorkspace().

Random workspaces are written to the database and given to the real JavaScript (run under Node); both must agree on
every task cost, every resolved report, every lake status and every budget row. A fixed seed list keeps it repeatable."""

import json
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.db.conftest import make_member
from tests.js_oracle import ask_js, needs_node, pilot_sites

pytestmark = needs_node

DHAKA = timezone(timedelta(hours=6))
TODAY = datetime.now(DHAKA).date()
SQUARE = "POLYGON((90.40 23.80, 90.41 23.80, 90.41 23.81, 90.40 23.81, 90.40 23.80))"
TASK_STATUSES = ["open", "in_progress", "blocked", "awaiting_verification", "completed", "cancelled"]
REPORT_STATUSES = ["pending", "under_review", "verified", "rejected"]
VERDICTS = ["decrease", "increase", "within_uncertainty", "not_reliable"]


def scenario(seed: int, sites: list[dict]) -> dict:
    """One random workspace in the shape the frontend keeps it in."""
    rng = random.Random(seed)
    site_ids = [site["id"] for site in sites]
    reports = [
        {"id": f"RPT-P{n}", "siteId": rng.choice(site_ids + [None]), "status": rng.choice(REPORT_STATUSES)}
        for n in range(rng.randint(0, 7))
    ]
    tasks = []
    for n in range(rng.randint(0, 9)):
        status = rng.choice(TASK_STATUSES)
        report = rng.choice(reports) if reports and rng.random() < 0.6 else None
        tasks.append(
            {
                "id": f"TL-P{n}",
                "siteId": report["siteId"] if report and report["siteId"] else rng.choice(site_ids),
                "reportId": report["id"] if report else None,
                "status": status,
                "estimatedCost": rng.choice([0, 1000, 2500, 8000]),
                # The frontend always sets a deadline (dueLabel(null) throws), so the scenarios do too.
                "dueDate": (TODAY + timedelta(days=rng.randint(-8, 8))).isoformat(),
                "resolution": {"outcome": rng.choice(["resolved", "partial", "not_resolved"])}
                if status == "completed"
                else None,
                "budgetTopUps": [{"amount": rng.choice([500, 1200])} for _ in range(rng.randint(0, 2))],
            }
        )
    expenses = []
    for n in range(rng.randint(0, 11)):
        task = rng.choice(tasks) if tasks and rng.random() < 0.7 else None
        expenses.append(
            {
                "id": f"EXP-P{n}",
                "taskId": task["id"] if task else None,
                # Mostly the task's own lake; sometimes another one (only old rows can), which counts as a direct expense.
                "siteId": task["siteId"] if task and rng.random() < 0.85 else rng.choice(site_ids),
                "amount": rng.choice([300, 750, 1500, 4200]),
                "approvalStatus": rng.choice(["approved", "approved", "pending", "rejected"]),
            }
        )
    comparisons = []
    for site_id in rng.sample(site_ids, rng.randint(0, 3)):
        comparisons.append(
            {
                "siteId": site_id,
                "result": {
                    "verdict": rng.choice(VERDICTS),
                    "reliable": rng.random() < 0.7,
                    "deltaM2": -4200,
                    "percent": -3.5,
                    "uncertaintyM2": 900,
                },
                "earlier": {"acquiredAt": "2025-02-10T04:30:00Z"},
                "later": {"acquiredAt": "2026-02-12T04:30:00Z"},
            }
        )
    decisions = {
        site_id: {"status": rng.choice(["needs_review", "confirmed", "inconclusive"])}
        for site_id in rng.sample(site_ids, rng.randint(0, 2))
    }
    return {
        "tasks": tasks,
        "expenses": expenses,
        "communityReports": reports,
        "customSites": [],
        "comparisons": comparisons,
        "decisions": decisions,
        "siteUpdates": {site_id: {"status": d["status"]} for site_id, d in decisions.items()},
        "siteBudgets": {site_id: rng.choice([0, 20000, 60000]) for site_id in site_ids if rng.random() < 0.8},
    }


async def load(db, workspace: dict, sites: list[dict]) -> None:
    """Writes the same workspace into the database."""
    reviewer = await make_member(db, "Oracle Reviewer", "oracle@t.test")
    # New expenses must name their task's own lake (migration 2600), but rows written before that rule were left as they
    # are, so the views still have to count them the way the frontend does. Rolled back with the rest.
    await db.execute("alter table expenses drop constraint expenses_task_site_fk")
    # The seed holds the pilot lakes already; these tests load their own copies (rolled back with the rest).
    await db.execute("delete from sites where id = any($1)", [site["id"] for site in sites])
    for index, site in enumerate(sites):
        offset = index * 0.02
        await db.execute(
            """insert into sites (id, name, location, type, area_ha, boundary, center, bbox, base_status)
               values ($1, $2, $3, 'lake', 12.5, ST_Translate(ST_GeomFromText($4, 4326), $5, 0),
                       ST_SetSRID(ST_MakePoint(90.405 + $5, 23.805), 4326), '[]', $6)""",
            site["id"],
            site["name"],
            site["location"] or "Dhaka",
            SQUARE,
            offset,
            site["status"],
        )
    for site_id, planned in workspace["siteBudgets"].items():
        await db.execute("insert into site_budgets (site_id, planned) values ($1, $2)", site_id, planned)
    for report in workspace["communityReports"]:
        await db.execute(
            """insert into community_reports (id, site_id, category, description, location, observed_at, status)
               values ($1, $2, 'waste_dumping', 'Plastic waste along the bank', ST_GeogFromText('POINT(90.405 23.805)'), $3, $4)""",
            report["id"],
            report["siteId"],
            TODAY,
            report["status"],
        )
        if report["status"] == "rejected":
            await db.execute(
                "insert into report_history (report_id, status, note) values ($1, 'rejected', 'Not at this lake')",
                report["id"],
            )
    for task in workspace["tasks"]:
        status = task["status"]
        await db.execute(
            """insert into tasks (id, title, site_id, report_id, origin, status, estimated_cost, due_date, resolution,
                                  blocked_reason, cancel_reason, completed_at)
               values ($1, 'Clear the bank', $2, $3, $4, $5, $6, $7, $8::jsonb,
                       case when $5 = 'blocked' then 'Waiting for the boat' end,
                       case when $5 = 'cancelled' then 'Not needed any more' end,
                       case when $5 = 'completed' then now() end)""",
            task["id"],
            task["siteId"],
            task["reportId"],
            "report" if task["reportId"] else "manual",
            status,
            task["estimatedCost"],
            date.fromisoformat(task["dueDate"]) if task["dueDate"] else None,
            json.dumps(task["resolution"]) if task["resolution"] else None,
        )
        for top_up in task["budgetTopUps"]:
            await db.execute(
                "insert into task_budget_topups (task_id, amount) values ($1, $2)", task["id"], top_up["amount"]
            )
    for expense in workspace["expenses"]:
        decided = expense["approvalStatus"] != "pending"
        await db.execute(
            """insert into expenses (id, task_id, site_id, category, amount, date, description, approval_status,
                                     auto_approved, reviewed_by, reviewed_at, review_note)
               values ($1, $2, $3, 'other', $4, $5, 'Boat hire', $6, $7, $8, $9, $10)""",
            expense["id"],
            expense["taskId"],
            expense["siteId"],
            expense["amount"],
            TODAY,
            expense["approvalStatus"],
            expense["approvalStatus"] == "approved",
            reviewer if decided else None,
            datetime.now(DHAKA) if decided else None,
            "Not a valid expense" if expense["approvalStatus"] == "rejected" else None,
        )
    # Comparisons need two observations each. Saved in the past, so any decision is later than they are.
    for index, comparison in enumerate(workspace["comparisons"]):
        ids = []
        for kind in ("earlier", "later"):
            scene = await db.fetchval(
                "insert into satellite_scenes (site_id, stac_id, captured_at) values ($1, $2, now()) returning id",
                comparison["siteId"],
                f"scene-{index}-{kind}",
            )
            ids.append(
                await db.fetchval(
                    """insert into satellite_observations (site_id, scene_id, method, quality, result)
                   values ($1, $2, 'ndwi-v1', 'good', '{}') returning id""",
                    comparison["siteId"],
                    scene,
                )
            )
        result = comparison["result"]
        await db.execute(
            """insert into comparisons (site_id, earlier_obs, later_obs, delta_m2, percent, uncertainty_m2, verdict, reliable, saved_at)
               values ($1, $2, $3, -4200, -3.5, 900, $4, $5, now() - interval '3 days')""",
            comparison["siteId"],
            ids[0],
            ids[1],
            result["verdict"],
            result["reliable"],
        )
    for site_id, decision in workspace["decisions"].items():
        await db.execute(
            "insert into site_decisions (site_id, status, reason, decided_by) values ($1, $2, 'Reviewed', $3)",
            site_id,
            decision["status"],
            reviewer,
        )


def close(a, b) -> bool:
    return abs(float(a) - float(b)) < 0.005


@pytest.mark.parametrize("seed", range(12))
async def test_views_agree_with_the_frontends_derivation(db, seed):
    sites = pilot_sites()
    workspace = scenario(seed, sites)
    await load(db, workspace, sites)
    # comparisons are listed newest first in the frontend; every one here was saved at the same moment, so any order is
    # the same except when two comparisons share a lake. Keep one per lake so "latest" is unambiguous.
    seen = set()
    workspace["comparisons"] = [
        c for c in workspace["comparisons"] if not (c["siteId"] in seen or seen.add(c["siteId"]))
    ]
    expected = ask_js("derive_oracle.mjs", workspace)

    tasks = {row["id"]: row for row in await db.fetch("select * from v_tasks")}
    for task in expected["tasks"]:
        row = tasks[task["id"]]
        for js, sql in [
            ("budget", "budget"),
            ("actualCost", "actual_cost"),
            ("pendingCost", "pending_cost"),
            ("extraBudget", "extra_budget"),
            ("remainingBudget", "remaining_budget"),
        ]:
            assert close(task[js], row[sql]), (seed, task["id"], js, task[js], row[sql])
        assert row["overdue"] is task["overdue"], (seed, task["id"], "overdue")

    reports = {row["id"]: row for row in await db.fetch("select id, resolved from v_reports")}
    for report in expected["reports"]:
        assert reports[report["id"]]["resolved"] is report["resolved"], (seed, report["id"])

    sites_view = {row["id"]: row for row in await db.fetch("select id, status, open_reports from v_sites")}
    for site in expected["sites"]:
        row = sites_view[site["id"]]
        assert (row["status"], row["open_reports"]) == (site["status"], site["openReports"]), (seed, site["id"])

    budgets = {row["site_id"]: row for row in await db.fetch("select * from v_site_budgets")}
    for site in expected["budgetRows"]:
        row = budgets[site["id"]]
        for js, sql in [("planned", "planned"), ("actual", "actual"), ("remaining", "remaining")]:
            assert close(site[js], row[sql]), (seed, site["id"], js, site[js], row[sql])
        assert (row["over_budget"], row["task_count"]) == (site["overBudget"], site["taskCount"]), (seed, site["id"])


# --- what the views add beyond the JavaScript -------------------------------------------------------------------------


async def test_a_newer_reliable_decrease_puts_a_decided_lake_back_to_needs_review(db):
    from tests.db.conftest import make_site

    site = await make_site(db)
    member = await make_member(db)
    await db.execute(
        "insert into site_decisions (site_id, status, reason, decided_by, decided_at) "
        "values ($1, 'inconclusive', 'Looks fine', $2, now() - interval '10 days')",
        site,
        member,
    )
    assert await db.fetchval("select status from v_sites where id = $1", site) == "inconclusive"
    scenes = [
        await db.fetchval(
            "insert into satellite_scenes (site_id, stac_id, captured_at) values ($1, $2, now()) returning id",
            site,
            f"s{i}",
        )
        for i in range(2)
    ]
    obs = [
        await db.fetchval(
            "insert into satellite_observations (site_id, scene_id, method, quality, result) "
            "values ($1, $2, 'ndwi-v1', 'good', '{}') returning id",
            site,
            scene,
        )
        for scene in scenes
    ]
    await db.execute(
        "insert into comparisons (site_id, earlier_obs, later_obs, delta_m2, uncertainty_m2, verdict, reliable) "
        "values ($1, $2, $3, -9000, 700, 'decrease', true)",
        site,
        obs[0],
        obs[1],
    )
    assert await db.fetchval("select status from v_sites where id = $1", site) == "needs_review"
    assert await db.fetchval("select public_group from v_sites where id = $1", site) == "attention"


async def test_a_saved_loss_that_rests_on_disagreeing_water_layers_is_corrected(db):
    """The migration gives comparisons saved before the agreement rule the verdict they would get today."""
    from tests.db.conftest import make_site

    async def lake(site_id, agreement, verdict="decrease"):
        site = await make_site(db, site_id, name=site_id)
        await db.execute("update sites set base_status = 'no_change' where id = $1", site)
        observations = []
        for index, value in enumerate((0.9, agreement)):
            scene = await db.fetchval(
                "insert into satellite_scenes (site_id, stac_id, captured_at) values ($1, $2, now()) returning id",
                site, f"{site}-{index}",
            )  # fmt: skip
            observations.append(
                await db.fetchval(
                    """insert into satellite_observations (site_id, scene_id, method, quality, result)
                       values ($1, $2, 'ndwi-v1', 'limited', to_jsonb($3::text)) returning id""",
                    site, scene, json.dumps({"agreement": value}),
                )
            )  # fmt: skip
        return await db.fetchval(
            """insert into comparisons (site_id, earlier_obs, later_obs, delta_m2, uncertainty_m2, verdict, reliable, warnings)
               values ($1, $2, $3, -9000, 700, $4, false, to_jsonb($5::text)) returning id""",
            site, *observations, verdict,
            json.dumps(["At least one image is of limited quality: x", "Far apart in the season."]),
        )  # fmt: skip

    stale, sound = await lake("stale-lake", 0.2), await lake("sound-lake", 0.6)
    assert await db.fetchval("select status from v_sites where id = 'stale-lake'") == "needs_review"
    migration = Path(__file__).parents[2] / "supabase/migrations/20260101002400_recheck_comparisons.sql"
    for _ in range(2):  # running it again changes nothing
        await db.execute(migration.read_text())
        row = await db.fetchrow("select verdict, reliable, delta_m2, warnings from comparisons where id = $1", stale)
        warnings = json.loads(row["warnings"])
        assert (row["verdict"], row["reliable"], row["delta_m2"]) == ("not_reliable", False, -9000)
        assert len(warnings) == 2 and "strongly disagree" in warnings[0] and warnings[1] == "Far apart in the season."
    assert await db.fetchval("select status from v_sites where id = 'stale-lake'") != "needs_review"
    assert await db.fetchval("select verdict from comparisons where id = $1", sound) == "decrease"


async def test_a_report_moves_through_the_residents_five_steps(db):
    from tests.db.conftest import make_site, make_task

    site = await make_site(db)
    stage = lambda: db.fetchval("select stage from v_reports where id = 'RPT-001'")  # noqa: E731
    await db.execute(
        "insert into community_reports (site_id, category, description, location, observed_at) "
        "values ($1, 'waste_dumping', 'Plastic waste along the bank', ST_GeogFromText('POINT(90.405 23.805)'), current_date)",
        site,
    )
    assert await stage() == "submitted"
    await db.execute("update community_reports set status = 'under_review'")
    assert await stage() == "under_review"
    await db.execute("update community_reports set status = 'verified'")
    assert await stage() == "verified"
    task = await make_task(db, site, report_id="RPT-001", origin="report")
    assert await stage() == "action_taken"
    await db.execute(
        "update tasks set status = 'completed', completed_at = now(), resolution = '{\"outcome\": \"resolved\"}' where id = $1",
        task,
    )
    assert await stage() == "resolved"
    await db.execute("update community_reports set status = 'rejected'")
    await db.execute(
        "insert into report_history (report_id, status, note) values ('RPT-001', 'rejected', 'Not at this lake')"
    )
    assert await stage() == "rejected"


async def test_the_browser_roles_cannot_read_the_views(db):
    # On Supabase the browser roles exist; on the throwaway database they are stand-ins with the same privileges.
    for view in ("v_tasks", "v_reports", "v_sites", "v_site_budgets"):
        allowed = await db.fetchval(
            "select has_table_privilege('anon', $1, 'select') or has_table_privilege('authenticated', $1, 'select')",
            view,
        )
        assert allowed is False, view
