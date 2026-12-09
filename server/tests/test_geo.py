import pytest

from app.core.errors import Invalid
from app.services import geo
from tests.js_oracle import needs_node, pilot_sites

SQUARE = [[23.80, 90.40], [23.80, 90.41], [23.81, 90.41], [23.81, 90.40]]
BOW_TIE = [[23.80, 90.40], [23.81, 90.41], [23.80, 90.41], [23.81, 90.40]]


def test_a_clean_outline_becomes_a_polygon():
    assert geo.outline_polygon(SQUARE).is_valid


def test_two_points_are_not_an_outline():
    with pytest.raises(Invalid) as caught:
        geo.outline_polygon(SQUARE[:2])
    assert caught.value.code == "outline_too_short"


def test_an_outline_that_crosses_itself_is_refused():
    with pytest.raises(Invalid) as caught:
        geo.outline_polygon(BOW_TIE)
    assert caught.value.message == "The outline crosses itself; redraw it."


def test_centre_and_box_are_worked_out_like_the_browser_does():
    centre, box = geo.centre_and_box(SQUARE)
    assert centre == [23.805, 90.405] and box == [23.80, 90.40, 23.81, 90.41]


@pytest.mark.parametrize(
    "name, slug",
    [("Gulshan Lake", "gulshan-lake"), ("  Gol Talab!! ", "gol-talab"), ("Hatirjheel (North)", "hatirjheel-north"),
     ("হাতিরঝিল", "site"), ("Café Pond", "cafe-pond")],
)  # fmt: skip
def test_slugs(name, slug):
    assert geo.slugify(name) == slug


@needs_node
def test_the_image_box_matches_the_frontends_for_every_pilot_lake():
    for site in pilot_sites():
        assert geo.image_box(site["bbox"]) == pytest.approx(site["imageBox"], abs=1e-5), site["id"]
