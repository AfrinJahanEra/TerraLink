"""The volunteer rules that need no database: what the form still needs, the certificate code, and trimming."""

import re

from app.services.volunteers import CODE_ALPHABET, MILESTONES, certificate_code, clean, missing_fields

FULL = {"phone": "01711000000", "district": "Dhaka", "area": "Mirpur", "has_experience": True,
        "experience": "Cleared a pond with a school club."}  # fmt: skip
SITES = [{"site_id": "hatirjheel", "kind": "available"}]


def test_a_complete_form_misses_nothing():
    assert missing_fields(FULL, SITES) == []


def test_an_empty_form_names_everything_it_still_needs():
    empty = {"phone": None, "district": None, "area": None, "has_experience": None, "experience": None}
    assert missing_fields(empty, []) == ["phone", "district", "area", "has_experience", "sites"]


def test_no_experience_is_a_valid_answer_but_unanswered_is_not():
    assert missing_fields({**FULL, "has_experience": False, "experience": None}, SITES) == []
    assert missing_fields({**FULL, "has_experience": None}, SITES) == ["has_experience"]


def test_saying_yes_to_experience_needs_a_description():
    assert missing_fields({**FULL, "experience": "   "}, SITES) == ["experience"]


def test_a_form_with_only_spaces_counts_as_empty():
    assert missing_fields({**FULL, "phone": "   ", "area": ""}, SITES) == ["phone", "area"]


def test_the_form_needs_at_least_one_lake():
    assert missing_fields(FULL, []) == ["sites"]


def test_clean_trims_and_turns_empty_into_none():
    assert clean("  Mirpur   10 ") == "Mirpur 10"
    assert clean("   ") is None and clean(None) is None


def test_certificate_codes_are_easy_to_read_and_do_not_repeat():
    codes = {certificate_code() for _ in range(500)}
    assert len(codes) == 500
    for code in codes:
        assert re.fullmatch(r"TLC-[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}", code)
        assert not set(code[4:].replace("-", "")) & set("01OI")  # nothing that looks like another character
    assert set(CODE_ALPHABET).isdisjoint("01OI")


def test_milestones_come_after_the_first_certificate_not_with_it():
    """The first contribution already has its own certificate, so a milestone at 1 would repeat it."""
    assert MILESTONES == (5, 10, 25)
