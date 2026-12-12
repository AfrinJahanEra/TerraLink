"""The water atlas pipeline (scripts/atlas): the pure parts, and the checks that guard the files the app reads."""

from datetime import date

import pytest
from shapely.geometry import box, shape

from scripts.atlas import boundaries
from scripts.atlas.common import image_box, last_complete_month, load_lakes, month_range, months_between, rounded, slug
from scripts.atlas.lakes import _summary_record, lake_reliability, outputs, visible_percent
from scripts.atlas.validate import validate
from tests.js_oracle import needs_node, pilot_sites


def test_months_run_across_years_and_include_both_ends():
    assert months_between("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]
    assert months_between("2026-03", "2026-03") == ["2026-03"]
    with pytest.raises(ValueError):
        months_between("2026-04", "2026-03")


def test_a_month_range_ends_on_the_first_of_the_next_month():
    assert month_range("2025-02") == ("2025-02-01", "2025-03-01")
    assert month_range("2025-12") == ("2025-12-01", "2026-01-01")


def test_the_last_complete_month_is_never_the_current_one():
    assert last_complete_month(date(2026, 12, 12)) == "2026-11"
    assert last_complete_month(date(2027, 1, 1)) == "2026-12"


def test_district_ids_are_stable_slugs():
    assert slug("Cox's Bazar") == "coxs-bazar"
    assert slug("Brahamanbaria") == "brahamanbaria"


def test_rounding_drops_not_a_number_and_keeps_structure():
    assert rounded({"a": [1.23456, float("nan")], "b": (2.0,), "c": "x"}, 2) == {
        "a": [1.23, None],
        "b": [2.0],
        "c": "x",
    }


@needs_node
def test_lake_image_boxes_match_the_app():
    """A lake month here must use the same crop as a comparison in the app, or the two would measure different areas."""
    lakes = load_lakes()
    sites = pilot_sites()
    assert len(sites) == 5
    for site in sites:
        assert image_box(lakes[site["id"]]["bbox"]) == site["imageBox"]


def test_neighbouring_districts_keep_a_shared_border_after_simplifying():
    raw = [
        {
            "type": "Feature",
            "properties": {"shapeName": "West"},
            "geometry": box(88.0, 22.0, 89.0, 23.0).__geo_interface__,
        },
        {
            "type": "Feature",
            "properties": {"shapeName": "East"},
            "geometry": box(89.0, 22.0, 90.0, 23.0).__geo_interface__,
        },
    ]
    drawn, stats = boundaries.build(raw)
    west, east = (shape(feature["geometry"]) for feature in stats)
    assert west.intersection(east).area == pytest.approx(0, abs=1e-12)  # no overlap
    assert west.union(east).area == pytest.approx(2.0, rel=1e-6)  # no gap
    assert [feature["properties"]["id"] for feature in drawn] == ["east", "west"]
    for feature in drawn:
        x, y = feature["properties"]["label"]
        assert shape(feature["geometry"]).contains(shape({"type": "Point", "coordinates": [x, y]}))
        assert feature["properties"]["areaKm2"] == pytest.approx(11_440, rel=0.02)  # 1 degree square near 22.5 N


def test_islands_too_small_to_see_are_left_off_the_drawing_only():
    island = box(89.5, 21.0, 89.501, 21.001)  # about 0.01 km2
    main = box(88.0, 22.0, 89.0, 23.0)
    raw = [{"type": "Feature", "properties": {"shapeName": "Coast"},
            "geometry": main.union(island).__geo_interface__}]  # fmt: skip
    drawn, stats = boundaries.build(raw)
    assert drawn[0]["geometry"]["type"] == "Polygon"
    assert shape(stats[0]["geometry"]).geom_type == "MultiPolygon"


def test_two_districts_with_the_same_id_are_refused():
    square = box(88, 22, 89, 23).__geo_interface__
    raw = [
        {"type": "Feature", "properties": {"shapeName": name}, "geometry": square}
        for name in ("Cox's Bazar", "Coxs Bazar")
    ]
    with pytest.raises(ValueError, match="same id"):
        boundaries.build(raw)


def _measured(month, water=50.0, waste=None, quality="suitable", agreement=0.9):
    record = {"m": month, "status": "measured", "waterHa": water, "uncertaintyHa": 1.0, "quality": quality,
              "agreement": agreement}  # fmt: skip
    if waste is not None:
        record["waste"] = waste
    return record


def test_the_summary_counts_findings_and_leaves_their_shapes_out():
    waste = {"usablePct": 90.0, "debris": 0.01, "floatingVegetation": 0.2, "findings": [
        {"c": "debris", "g": [[[90.4, 23.7]]]}, {"c": "floating_vegetation", "g": []}, {"c": "floating_vegetation", "g": []},
    ]}  # fmt: skip
    summary = _summary_record(_measured("2025-02", waste=waste))
    assert summary["waste"]["counts"] == {"debris": 1, "floating_vegetation": 2}
    assert "findings" not in summary["waste"]
    cloudy = _summary_record(_measured("2025-07", waste={"usablePct": 20.0}))
    assert "waste" not in cloudy  # too little of the lake seen: no shares, no counts
    hazy = _summary_record(_measured("2025-08", waste=waste, quality="limited"))
    assert "waste" not in hazy  # only months of full quality show waste
    assert "waste" not in _summary_record(_measured("2025-02", waste=waste), reliable=False)


def test_outputs_list_every_month_and_mark_small_lakes_as_not_measurable():
    lakes = {"big": {"name": "Big Lake", "areaHa": 12.0}, "tiny": {"name": "Tiny Pond", "areaHa": 0.6}}
    months = ["2025-01", "2025-02"]
    results = {"big": {"2025-01": _measured("2025-01", waste={"usablePct": 95, "debris": 0, "floatingVegetation": 0,
                                                              "findings": [{"c": "debris", "g": [], "p": 0.9}]})}}  # fmt: skip
    summary, findings = outputs(lakes, months, results, "segformer_b0@v1")
    big = summary["lakes"]["big"]
    assert [record["m"] for record in big["months"]] == months
    assert big["months"][1] == {"m": "2025-02", "status": "missing"}
    assert summary["lakes"]["tiny"] == {"name": "Tiny Pond", "areaHa": 0.6, "measurable": False}
    assert list(findings["big"]["months"]) == ["2025-01"]


def _write(path, data):
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def _districts(n=64):
    feature = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []}}
    return {"features": [{**feature, "properties": {"id": f"d{i}", "areaKm2": 100.0, "label": [90.0, 23.5]}}
                         for i in range(n)]}  # fmt: skip


def _series(years, permanent=10.0):
    return {"permanent": [permanent] * len(years), "seasonal": [5.0] * len(years), "noData": [1.0] * len(years)}


def test_validation_accepts_whole_files_and_skips_missing_ones(tmp_path):
    assert validate(tmp_path) == []
    _write(tmp_path / "districts.geojson", _districts())
    years = {"jrc": [2020, 2021], "dw": [2021]}
    change = {"lost": 1.0, "gained": 0.5, "toSeasonal": 0.0}
    _write(tmp_path / "country.json", {"years": years, "districts": {
        f"d{i}": {"jrc": _series(years["jrc"]), "dw": _series(years["dw"]), "change": change} for i in range(64)}})  # fmt: skip
    assert validate(tmp_path) == []


def test_validation_finds_impossible_figures(tmp_path):
    _write(tmp_path / "districts.geojson", _districts())
    years = {"jrc": [2021], "dw": [2021]}
    districts = {f"d{i}": {"jrc": _series([2021]), "dw": _series([2021]), "change": {"lost": 0, "gained": 0,
                 "toSeasonal": 0}} for i in range(64)}  # fmt: skip
    districts["d3"]["jrc"] = _series([2021], permanent=500.0)  # more water than the district's 100 km2
    districts["d4"]["dw"]["seasonal"] = [-1.0]
    _write(tmp_path / "country.json", {"years": years, "districts": districts})
    problems = validate(tmp_path)
    assert any("d3 jrc 2021" in problem for problem in problems)
    assert any("d4 dw seasonal" in problem for problem in problems)


def test_validation_finds_a_lake_with_more_water_than_it_holds(tmp_path):
    _write(tmp_path / "lakes.json", {"months": ["2025-01"], "lakes": {"big": {"areaHa": 10.0, "measurable": True,
            "months": [_measured("2025-01", water=40.0)]}}})  # fmt: skip
    assert validate(tmp_path) == ["big 2025-01: more water than the lake can hold."]


def test_the_committed_atlas_files_are_whole():
    """The files in app/public/atlas are what visitors see; they must pass the same checks as a fresh build."""
    from scripts.atlas.common import DEFAULT_OUT

    assert validate(DEFAULT_OUT) == []


def test_a_lake_is_followed_only_when_its_water_can_be_told_from_the_banks():
    clear = [_measured(f"2025-{m:02d}", agreement=0.9) for m in range(1, 9)]
    assert lake_reliability(clear)["reliable"] is True
    # Ramna: NDWI and ESA's water layer almost never agree, because the water is green and shaded.
    green = [_measured(f"2025-{m:02d}", agreement=0.05, quality="limited") for m in range(1, 9)]
    assert lake_reliability(green) == {"reliable": False, "agreement": 0.05, "suitableShare": 0.0}
    mostly_hazy = clear[:3] + [_measured(f"2026-{m:02d}", quality="limited") for m in range(1, 6)]
    assert lake_reliability(mostly_hazy)["reliable"] is False
    assert lake_reliability([{"m": "2025-01", "status": "cloudy"}])["reliable"] is False


def test_an_unreliable_lake_shows_no_waste_and_no_patches():
    waste = {
        "usablePct": 95,
        "debris": 0.5,
        "floatingVegetation": 0.0,
        "findings": [{"c": "debris", "g": [], "p": 0.9}],
    }
    lakes = {"green": {"name": "Green Lake", "areaHa": 3.0}}
    results = {"green": {f"2025-{m:02d}": _measured(f"2025-{m:02d}", water=1.0, waste=waste, agreement=0.03)
                         for m in range(1, 4)}}  # fmt: skip
    summary, findings = outputs(lakes, ["2025-01", "2025-02", "2025-03"], results, "segformer_b0@v1")
    lake = summary["lakes"]["green"]
    assert lake["reliable"] is False and lake["agreement"] == 0.03
    assert all("waste" not in record for record in lake["months"])
    assert findings["green"]["months"] == {}


def test_the_visible_share_counts_the_whole_lake_not_zero():
    """Regression: the whole-lake mask once came out empty (class 0 counts as no data), giving shares like 74,400%."""
    import numpy as np
    from pyproj import Transformer

    lake = load_lakes()["ramna-lake"]
    west, south, east, north = image_box(lake["bbox"])
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32646", always_xy=True)
    x0, y1 = to_utm.transform(west, north)
    x1, y0 = to_utm.transform(east, south)
    width, height = int((x1 - x0) // 10) + 1, int((y1 - y0) // 10) + 1
    grid = {"origin_x": x0, "origin_y": y1, "resolution": 10.0, "epsg": 32646}
    from app.ml import satellite_waste as sw

    clear = np.full((height, width), 6, dtype=np.uint8)
    assert visible_percent(lake, clear, sw.build_lake_mask(lake["ring"], lake["holes"], clear, **grid), grid) == 100.0
    clouded = clear.copy()
    clouded[: height // 2] = 9  # the northern half under cloud
    share = visible_percent(lake, clouded, sw.build_lake_mask(lake["ring"], lake["holes"], clouded, **grid), grid)
    assert 0 < share < 100


def test_a_record_that_covers_part_of_a_district_is_checked_against_what_it_covers(tmp_path):
    _write(tmp_path / "districts.geojson", _districts())
    years = {"jrc": [2021], "dw": [2021]}
    change = {"lost": 0, "gained": 0, "toSeasonal": 0}

    def district(extent):
        jrc = {"permanent": [10.0], "seasonal": [20.0], "noData": [30.0], "extent": extent}
        return {"jrc": jrc, "dw": _series([2021]), "change": change}

    fine = {f"d{i}": district([100.0]) for i in range(64)}  # 60 km2 of water and no data in 100 km2 covered
    _write(tmp_path / "country.json", {"years": years, "districts": fine})
    assert validate(tmp_path) == []
    fine["d7"] = district([40.0])  # 60 km2 cannot fit in 40 km2
    _write(tmp_path / "country.json", {"years": years, "districts": fine})
    assert any("d7 jrc 2021" in problem and "covers" in problem for problem in validate(tmp_path))
