"""The scoring of the evaluation script (scripts/docs_eval.py), without a database or Gemini."""

import json
from pathlib import Path
from uuid import uuid4

import pytest

from app.repositories.documents import Hit
from scripts.docs_eval import (
    Question,
    Source,
    at_threshold,
    citations_exist,
    covers,
    found_share,
    load_questions,
    report,
)


def hit(title="Water Act 2013", pages=(14, 14), similarity=0.7):
    return Hit(1, uuid4(), title, None, pages[0], pages[1], None, "text", similarity)


def test_a_passage_counts_when_it_is_from_the_document_and_holds_the_page():
    assert covers(hit(), Source("water act", (14,)))
    assert covers(hit(pages=(13, 15)), Source("Water Act", (14,)))  # a passage that runs over the page
    assert not covers(hit(pages=(20, 20)), Source("Water Act", (14,)))
    assert not covers(hit(title="Ramsar Handbook"), Source("Water Act", (14,)))
    assert covers(hit(pages=(99, 99)), Source("Water Act"))  # no page named: any page of the document


def test_a_multi_step_question_is_only_complete_when_every_source_is_found():
    question = Question("q", "multi_step", "?", (Source("Water Act", (14,)), Source("Ramsar")))
    assert found_share([hit(), hit(title="Ramsar Handbook")], question) == 1.0
    assert found_share([hit()], question) == 0.5
    assert found_share([], question) == 0.0


def test_a_question_the_documents_cannot_answer_is_right_only_when_nothing_is_found():
    question = Question("q", "none", "?", ())
    assert found_share([], question) == 1.0 and found_share([hit()], question) == 0.0


def test_a_stricter_threshold_drops_the_weak_hits_and_keeps_the_best_eight():
    raw = [hit(similarity=0.9), hit(similarity=0.5), hit(similarity=0.3)]
    assert [h.similarity for h in at_threshold(raw, 0.45)] == [0.9, 0.5]
    assert len(at_threshold([hit()] * 20, 0.1)) == 8


def test_the_report_groups_by_kind_and_shows_what_a_threshold_would_do():
    lookup = Question("a", "lookup", "?", (Source("Water Act", (14,)),))
    none = Question("b", "none", "?", ())
    results = {"lookup": [(lookup, [hit(similarity=0.6)])], "none": [(none, [hit(similarity=0.4)])]}
    assert report(results, 0.35) == {
        "lookup": (1, 1.0, 1.0),
        "none": (1, 0.0, 0.0),
    }  # 0.4 passes: the none question fails
    assert report(results, 0.5) == {"lookup": (1, 1.0, 1.0), "none": (1, 1.0, 1.0)}  # 0.4 is dropped: it is right


def test_citations_must_all_point_at_real_passages():
    assert citations_exist([{"exists": True}, {"exists": True}]) == 1.0
    assert citations_exist([{"exists": True}, {"exists": False}]) == 0.5
    assert citations_exist([]) == 1.0


def test_a_question_that_expects_an_answer_must_say_where_it_is():
    with pytest.raises(ValueError, match="needs an `expect`"):
        load_questions([{"id": "q1", "question": "What?"}])
    assert load_questions([{"id": "q2", "kind": "none", "question": "Why?"}])[0].expect == ()


def test_the_example_question_file_loads():
    path = Path(__file__).resolve().parents[1] / "scripts" / "docs_eval_questions.json"
    questions = load_questions(json.loads(path.read_text(encoding="utf-8")))
    assert {q.kind for q in questions} == {"lookup", "multi_step", "overview", "none"}
