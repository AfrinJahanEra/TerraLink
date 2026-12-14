"""The five MCP tools, called through a real MCP client the way Claude Code calls them (fakes for the database)."""

from app.mcp.tools import TOOLS


async def call(mcp_app, tool, role="manager", **arguments):
    async with mcp_app.session(mcp_app.key(role)) as session:
        return await session.call_tool(tool, arguments)


def error_text(result) -> str:
    assert result.is_error, result.structured_content
    return result.content[0].text


async def test_the_server_lists_exactly_the_five_read_only_tools(mcp_app):
    async with mcp_app.session(mcp_app.key()) as session:
        listed = (await session.list_tools()).tools
    assert [tool.name for tool in listed] == [module.NAME for module in TOOLS]
    for tool in listed:
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.output_schema, tool.name


# --- get_lake_info --------------------------------------------------------------------------------------------------


async def test_lake_info_lists_every_lake_without_outlines(mcp_app):
    result = await call(mcp_app, "get_lake_info")
    data = result.structured_content
    assert data["count"] == 2
    assert [lake["id"] for lake in data["lakes"]] == ["gulshan", "hatirjheel"]
    assert all(lake["outline_geojson"] is None for lake in data["lakes"])
    assert data["summary"] == "2 water bodies; 1 need review; 2 open reports."


async def test_one_lake_by_name_comes_with_a_geojson_outline(mcp_app):
    data = (await call(mcp_app, "get_lake_info", lake="gulshan lake")).structured_content
    assert data["count"] == 1
    lake = data["lakes"][0]
    assert lake["id"] == "gulshan" and lake["name_bn"] == "গুলশান লেক"
    ring = lake["outline_geojson"]["coordinates"][0]
    assert lake["outline_geojson"]["type"] == "Polygon"
    assert ring[0] == [90.40, 23.78]  # [lon, lat], as GeoJSON wants
    assert ring[0] == ring[-1]  # closed
    assert lake["latest_decision"]["status"] == "confirmed"
    assert "decided_by" not in lake["latest_decision"]


async def test_a_lake_is_found_by_id_bangla_name_or_a_unique_part_of_its_name(mcp_app):
    for ref in ("hatirjheel", "HATIRJHEEL", "গুলশান লেক", "Gulsh"):
        result = await call(mcp_app, "get_lake_info", lake=ref)
        assert not result.is_error, ref
        assert result.structured_content["count"] == 1


async def test_an_unknown_or_ambiguous_lake_is_refused_not_guessed(mcp_app):
    assert "No water body is called 'Dhanmondi'" in error_text(await call(mcp_app, "get_lake_info", lake="Dhanmondi"))
    ambiguous = error_text(await call(mcp_app, "get_lake_info", lake="h"))
    assert "matches more than one" in ambiguous and "gulshan" in ambiguous and "hatirjheel" in ambiguous


# --- get_satellite_analysis -----------------------------------------------------------------------------------------


async def test_satellite_comparisons_come_in_hectares_with_dates(mcp_app):
    data = (await call(mcp_app, "get_satellite_analysis", lake="Gulshan Lake")).structured_content
    assert data["lake_id"] == "gulshan" and data["count"] == 1
    comparison = data["comparisons"][0]
    assert comparison["earlier_date"] == "2025-01-10" and comparison["later_date"] == "2026-01-12"
    assert comparison["earlier_water_ha"] == 40.0 and comparison["later_water_ha"] == 37.5
    assert comparison["change_ha"] == -2.5 and comparison["uncertainty_ha"] == 0.4
    assert comparison["change_percent"] == -6.2  # -6.25 to one place, as Python rounds it
    assert "-2.50 ha" in data["summary"] and "decrease" in data["summary"]


async def test_a_lake_without_comparisons_says_so(mcp_app):
    data = (await call(mcp_app, "get_satellite_analysis", lake="hatirjheel")).structured_content
    assert data["count"] == 0 and "No satellite comparison" in data["summary"]


async def test_limits_outside_the_range_are_refused(mcp_app):
    result = await call(mcp_app, "get_satellite_analysis", lake="gulshan", limit=500)
    assert result.is_error


# --- get_waste_detection --------------------------------------------------------------------------------------------


async def test_waste_detection_hides_oil_unless_asked_like_the_lake_page(mcp_app):
    data = (await call(mcp_app, "get_waste_detection", lake="gulshan")).structured_content
    assert [f["waste_class"] for f in data["satellite_findings"]] == ["debris"]
    with_oil = (await call(mcp_app, "get_waste_detection", lake="gulshan", include_oil=True)).structured_content
    assert sorted(f["waste_class"] for f in with_oil["satellite_findings"]) == ["debris", "oil"]


async def test_waste_detection_shows_only_scanned_photos(mcp_app):
    data = (await call(mcp_app, "get_waste_detection", lake="gulshan")).structured_content
    assert [check["report_id"] for check in data["photo_checks"]] == ["R-1"]
    check = data["photo_checks"][0]
    assert check["has_waste"] is True and check["severity"] == "high" and check["waste_types"] == ["Plastic"]
    assert check["confidence"] == 0.912
    assert (
        data["summary"]
        == "Gulshan Lake: 1 satellite finding (1 confirmed by the manager); 1 resident photo check, waste seen in 1."
    )


# --- get_project_tasks ----------------------------------------------------------------------------------------------


async def test_the_manager_sees_unfinished_tasks_by_default(mcp_app):
    data = (await call(mcp_app, "get_project_tasks")).structured_content
    assert [t["id"] for t in data["tasks"]] == ["T-1", "T-2"]
    assert data["total"] == 2 and data["shown"] == 2
    assert data["summary"] == "2 tasks: 1 overdue, 0 blocked."


async def test_task_filters(mcp_app):
    finished = (await call(mcp_app, "get_project_tasks", include_finished=True)).structured_content
    assert finished["total"] == 3
    done = (await call(mcp_app, "get_project_tasks", status="completed")).structured_content
    assert [t["id"] for t in done["tasks"]] == ["T-3"]
    low = (await call(mcp_app, "get_project_tasks", priority="Low")).structured_content
    assert [t["id"] for t in low["tasks"]] == ["T-2"]
    late = (await call(mcp_app, "get_project_tasks", overdue_only=True)).structured_content
    assert [t["id"] for t in late["tasks"]] == ["T-1"]
    at_lake = (await call(mcp_app, "get_project_tasks", lake="hatirjheel", include_finished=True)).structured_content
    assert [t["id"] for t in at_lake["tasks"]] == ["T-3"]
    one = (await call(mcp_app, "get_project_tasks", limit=1)).structured_content
    assert one["total"] == 2 and one["shown"] == 1 and "(showing 1)" in one["summary"]


async def test_an_unknown_status_is_refused(mcp_app):
    assert (await call(mcp_app, "get_project_tasks", status="lost")).is_error


async def test_tasks_carry_their_money_but_not_their_notes(mcp_app):
    task = (await call(mcp_app, "get_project_tasks")).structured_content["tasks"][0]
    assert task["budget_bdt"] == 20_000 and task["actual_cost_bdt"] == 5_000 and task["remaining_budget_bdt"] == 15_000
    assert task["assignee"] == "Karim Uddin" and task["lake_name"] == "Gulshan Lake"
    assert "description" not in task and "comments" not in task


# --- get_project_costs ----------------------------------------------------------------------------------------------


async def test_project_costs_match_the_budget_page(mcp_app):
    data = (await call(mcp_app, "get_project_costs")).structured_content
    assert data["currency"] == "BDT"
    assert data["planned_total_bdt"] == 800_000
    assert data["spent_bdt"] == 29_000
    assert data["committed_to_open_tasks_bdt"] == 30_000  # T-1 and T-2: 15,000 each; T-3 is completed
    assert data["remaining_bdt"] == 771_000
    assert [lake["lake_id"] for lake in data["lakes"]] == ["gulshan", "hatirjheel"]


async def test_costs_for_one_lake(mcp_app):
    data = (await call(mcp_app, "get_project_costs", lake="Hatirjheel")).structured_content
    assert [lake["lake_id"] for lake in data["lakes"]] == ["hatirjheel"]
    assert data["planned_total_bdt"] == 300_000 and data["spent_bdt"] == 19_000
    assert data["committed_to_open_tasks_bdt"] == 0  # its only task is completed
    assert data["summary"].startswith("Hatirjheel: planned BDT 300,000, spent BDT 19,000")
