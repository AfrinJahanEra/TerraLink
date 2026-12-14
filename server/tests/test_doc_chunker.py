"""Cutting a document into passages and reading a PDF (docs/DOCUMENT_SEARCH.md). No database, no network."""

import pytest

from app.services import doc_extract
from app.services.doc_chunker import (
    OVERLAP_TOKENS,
    TARGET_TOKENS,
    Page,
    chunk_pages,
    clean_text,
    estimate_tokens,
    strip_page_furniture,
)
from app.services.doc_extract import DocumentUnreadable, bangla_share, check_text, extract_pages
from tests.doc_fakes import make_pdf, sentences

# --- cleaning ------------------------------------------------------------------------------------------------------


def test_a_word_cut_by_a_line_break_is_joined_but_a_real_hyphen_is_kept():
    assert clean_text("the wa-\nter level") == "the water level"
    assert clean_text("Dhaka-\nBangla road") == "Dhaka-\nBangla road"  # a capital after it: this is a real hyphen


def test_text_is_put_in_one_unicode_form_and_soft_hyphens_go():
    assert clean_text("é") == "é"
    assert clean_text("la­ke") == "lake"


def test_the_repeating_header_and_page_numbers_are_removed_from_every_page():
    pages = [
        Page(n, f"Water Act 2013 | Page {n}\n{body}.\nMore words about {body}.\n{n}")
        for n, body in enumerate(["alpha", "bravo", "charlie", "delta", "echo"], 1)
    ]
    cleaned = strip_page_furniture(pages)
    for page, body in zip(cleaned, ["alpha", "bravo", "charlie", "delta", "echo"], strict=True):
        assert "Water Act" not in page.text
        assert not page.text.strip().endswith(str(page.number))
        assert page.text.startswith(body)


def test_bangla_page_numbers_are_removed_too():
    pages = [Page(1, "প্রথম অংশ এখানে।\n৩"), Page(2, "দ্বিতীয় অংশ এখানে।\nপৃষ্ঠা ৪")]
    assert [page.text for page in strip_page_furniture(pages)] == ["প্রথম অংশ এখানে।", "দ্বিতীয় অংশ এখানে।"]


def test_a_short_document_keeps_a_header_it_cannot_prove_repeats():
    pages = [Page(n, f"Lake Rules\nBody number {n} is long enough.") for n in (1, 2, 3)]
    assert all(page.text.startswith("Lake Rules") for page in strip_page_furniture(pages))


# --- passages ------------------------------------------------------------------------------------------------------


def paragraphs(count: int, per_paragraph: int = 4) -> str:
    """Paragraphs of four sentences (about 80 tokens each), separated by blank lines."""
    out = []
    for p in range(count):
        out.append(
            " ".join(
                f"Sentence {p}.{s} describes the regular monitoring of the lake shore." for s in range(per_paragraph)
            )
        )
    return "\n\n".join(out)


def test_passages_stay_within_the_target_size_and_keep_their_pages():
    pages = [Page(n, paragraphs(5)) for n in range(1, 7)]
    chunks = chunk_pages(pages)
    assert len(chunks) >= 4
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    assert all(c.tokens <= TARGET_TOKENS * 1.1 for c in chunks)
    assert chunks[0].page_start == 1 and chunks[-1].page_end == 6
    assert all(c.page_start <= c.page_end for c in chunks)
    assert [c.page_start for c in chunks] == sorted(c.page_start for c in chunks)


def test_a_passage_opens_with_the_last_sentences_of_the_one_before():
    chunks = chunk_pages([Page(n, paragraphs(5)) for n in range(1, 4)])
    for before, after in zip(chunks, chunks[1:], strict=False):
        last_sentence = before.body.rsplit(". ", 1)[-1].strip()
        assert last_sentence in after.body, "the passages do not overlap"
    carried = estimate_tokens(chunks[1].body.split("\n\n")[0])
    assert carried <= TARGET_TOKENS  # sanity: the overlap is a few sentences, not a whole passage
    assert OVERLAP_TOKENS < TARGET_TOKENS


def test_nothing_is_lost_between_passages():
    pages = [Page(n, paragraphs(3)) for n in range(1, 5)]
    joined = " ".join(c.body for c in chunk_pages(pages))
    for p in range(3):
        assert f"Sentence {p}.0" in joined and f"Sentence {p}.3" in joined


def test_a_paragraph_longer_than_a_passage_is_cut_at_sentence_ends():
    text = " ".join(sentences("river", 120))  # one paragraph with no blank line, far over 450 tokens
    chunks = chunk_pages([Page(1, text)])
    assert len(chunks) >= 3
    assert all(c.tokens <= TARGET_TOKENS * 1.1 for c in chunks)
    assert all(c.body.rstrip().endswith(".") for c in chunks)  # cut where a sentence ended, never in the middle


def test_one_endless_sentence_is_cut_at_word_breaks():
    chunks = chunk_pages([Page(1, "word " * 3000)])
    assert len(chunks) >= 3
    assert all(c.tokens <= TARGET_TOKENS * 1.1 for c in chunks)


def test_bangla_is_cut_at_the_danda():
    sentence = "জলাভূমি সংরক্ষণ আইন অনুযায়ী লেকের পাড়ে নির্মাণ নিষিদ্ধ।"
    chunks = chunk_pages([Page(1, " ".join([sentence] * 120))])
    assert len(chunks) >= 2
    assert all(c.body.rstrip().endswith("।") for c in chunks)


def test_a_numbered_or_capitalised_line_after_a_sentence_is_the_heading():
    text = "1. Definitions\nIn this Act a lake means a body of water.\n\nCHAPTER TWO\nA permit is required."
    chunks = chunk_pages([Page(1, text)])
    assert len(chunks) == 1 and chunks[0].heading == "1. Definitions"
    assert "CHAPTER TWO" in chunks[0].body  # the heading stays in the text, which keyword search can use


def test_an_ordinary_short_line_is_not_taken_for_a_heading():
    chunks = chunk_pages([Page(1, "The lake is large.\nDhaka is big\nIt rains in June.")])
    assert chunks[0].heading is None


def test_a_tiny_last_part_joins_the_passage_before_it_instead_of_standing_alone():
    chunks = chunk_pages([Page(1, paragraphs(6)), Page(2, "Short ending.")])
    assert "Short ending." in chunks[-1].body
    assert chunks[-1].tokens >= 40 or len(chunks) == 1


def test_an_empty_document_has_no_passages():
    assert chunk_pages([]) == []
    assert chunk_pages([Page(1, "   \n\n  ")]) == []


# --- reading a PDF -------------------------------------------------------------------------------------------------


def readable_pages(count=3):
    return [sentences(f"topic{i}", 4) for i in range(count)]


def test_the_text_of_a_real_pdf_is_read_page_by_page():
    pages = extract_pages(make_pdf(readable_pages()))
    assert [p.number for p in pages] == [1, 2, 3]
    assert "topic0" in pages[0].text and "topic2" in pages[2].text


def test_a_file_that_is_not_a_pdf_is_refused_with_a_reason():
    with pytest.raises(DocumentUnreadable, match="could not be read as a PDF"):
        extract_pages(b"%PDF-1.4 this is not really a pdf")


def test_a_scan_with_no_text_layer_asks_for_ocr():
    with pytest.raises(DocumentUnreadable, match="OCR"):
        extract_pages(make_pdf([["x"], ["y"], ["z"]]))


def test_a_document_over_the_page_limit_is_asked_to_be_split(monkeypatch):
    monkeypatch.setattr(doc_extract, "MAX_PAGES", 2)
    with pytest.raises(DocumentUnreadable, match="limit is 2"):
        extract_pages(make_pdf(readable_pages(3)))


def test_broken_font_text_is_refused():
    text = "�" * 40 + "x" * 200
    with pytest.raises(DocumentUnreadable, match="font"):
        check_text([Page(1, text)], "en")


def test_a_bangla_document_whose_text_is_latin_gibberish_is_refused():
    gibberish = "Kjvb Avjv mvwn Zvwjev ev½vwj " * 20  # what a legacy Bangla font (Bijoy) extracts as
    with pytest.raises(DocumentUnreadable, match="Unicode"):
        check_text([Page(1, gibberish)], "bn")
    check_text([Page(1, gibberish)], "mixed")  # not declared as Bangla: nothing to check


def test_real_bangla_unicode_passes_the_bangla_check():
    text = "জলাভূমি সংরক্ষণ আইন অনুযায়ী লেকের পাড়ে নির্মাণ নিষিদ্ধ। " * 5
    check_text([Page(1, text)], "bn")
    assert bangla_share(text) > 0.9 and bangla_share("hello") == 0.0 and bangla_share("") == 0.0
