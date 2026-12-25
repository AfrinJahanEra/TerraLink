"""Finding lake and organisation names in text (app/services/doc_tags.py). Pure: no database."""

from app.services.doc_tags import Entity, TagMatcher, entity_key, normalise, variants

GULSHAN = Entity(1, "lake", "Gulshan-Baridhara Lake", "গুলশান-বারিধারা লেক")
HATIRJHEEL = Entity(2, "lake", "Hatirjheel", "হাতিরঝিল", ("Hatir Jheel",))
GOL_TALAB = Entity(3, "lake", "Gol Talab")
DNCC = Entity(4, "organisation", "DNCC")
ENTITIES = [GULSHAN, HATIRJHEEL, GOL_TALAB, DNCC]


def test_names_differing_only_in_case_and_punctuation_are_one_key():
    assert normalise("Gulshan-Baridhara Lake!") == "gulshan baridhara lake"
    assert entity_key("  GULSHAN   baridhara lake ") == entity_key("Gulshan–Baridhara Lake")
    assert normalise("ঢাকা, বাংলাদেশ।") == "ঢাকা বাংলাদেশ"


def test_a_compound_lake_name_is_also_known_by_its_parts_without_the_generic_word():
    assert {"gulshan baridhara lake", "gulshan", "baridhara"} <= variants(GULSHAN)
    assert "lake" not in variants(GULSHAN)
    assert "gol talab" in variants(GOL_TALAB) and "gol" not in variants(GOL_TALAB)  # too short alone


def test_a_lake_is_found_by_any_of_its_names():
    matcher = TagMatcher(ENTITIES)
    assert matcher.match("The Gulshan Lake needs a permit.") == {1: 1}
    assert matcher.match("Baridhara is part of it") == {1: 1}
    assert matcher.match("Work at Hatir Jheel and Hatirjheel, twice") == {2: 2}
    assert matcher.match("the lake at Gol Talab") == {3: 1}


def test_mentions_are_counted_and_several_entities_can_be_in_one_passage():
    matcher = TagMatcher(ENTITIES)
    found = matcher.match("DNCC runs Gulshan. Gulshan lake is cleaned by DNCC and Hatirjheel staff.")
    assert found == {1: 2, 2: 1, 4: 2}


def test_a_latin_name_must_be_a_whole_word():
    matcher = TagMatcher([Entity(9, "lake", "Ramna Lake")])
    assert matcher.match("the Ramna lake") == {9: 1}
    assert matcher.match("Ramnagar is a different place") == {}
    assert TagMatcher(ENTITIES).match("a golden talab") == {}


def test_a_bangla_name_is_found_with_an_ending_on_it():
    matcher = TagMatcher(ENTITIES)
    assert matcher.match("গুলশানের লেকের পানি") == {1: 1}
    assert matcher.match("হাতিরঝিল প্রকল্প") == {2: 1}


def test_a_name_two_entities_share_is_ignored_not_guessed():
    first = Entity(1, "lake", "Banani Lake")
    second = Entity(2, "lake", "Banani Pond")  # both are also "banani"
    matcher = TagMatcher([first, second])
    assert matcher.match("near Banani today") == {}
    assert matcher.match("Banani Lake") == {1: 1}


def test_text_with_no_names_and_an_empty_list_match_nothing():
    assert TagMatcher(ENTITIES).match("") == {}
    assert TagMatcher(ENTITIES).match("Water must be protected.") == {}
    assert TagMatcher([]).match("Gulshan Lake") == {}
