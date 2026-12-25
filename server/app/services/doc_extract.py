"""Reads the text of a PDF, page by page (docs/DOCUMENT_SEARCH.md).

A PDF is a drawing, not text: the words are only there when the file has a text layer. Three kinds of file do not read
cleanly, and each is refused with a reason an admin can act on instead of being indexed as noise:

- a scan (pictures of pages): no text layer, so it needs OCR first;
- a file with a broken font table: the reader returns replacement characters;
- an older Bangla PDF made with a legacy font (Bijoy, SutonnyMJ): the reader returns Latin gibberish, not Bangla.
"""

from __future__ import annotations

import io
import logging

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.services.doc_chunker import Page, clean_text, strip_page_furniture

log = logging.getLogger("terralink.documents")

# One job embeds every passage of the file, so a very long file is asked to be split instead.
MAX_PAGES = 600
# Fewer characters per page than this on average means the pages are pictures.
MIN_CHARS_PER_PAGE = 80
# A reader that cannot map a font returns U+FFFD. This share of them means the text is not usable.
MAX_BROKEN_SHARE = 0.02
# For a document declared as Bangla: the share of its letters that must be Bangla.
MIN_BANGLA_SHARE = 0.3


class DocumentUnreadable(Exception):
    """The file cannot be searched. The message is shown to the admin, so it says what to do."""


def bangla_share(text: str) -> float:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    return sum("ঀ" <= ch <= "৿" for ch in letters) / len(letters)


def check_text(pages: list[Page], language: str) -> None:
    """Raises DocumentUnreadable when the pages carry no usable text. `language` is en, bn or mixed."""
    text = "".join(page.text for page in pages)
    if len(text.strip()) < MIN_CHARS_PER_PAGE * len(pages):
        raise DocumentUnreadable(
            "This PDF has almost no text: it looks like scanned pictures of pages. Run OCR on it first, then add it again."
        )
    if text.count("�") > MAX_BROKEN_SHARE * len(text):
        raise DocumentUnreadable(
            "The text in this PDF could not be read correctly (a font problem). Export it again from the original file."
        )
    if language == "bn" and bangla_share(text) < MIN_BANGLA_SHARE:
        raise DocumentUnreadable(
            "This PDF is marked as Bangla, but its text is not Bangla Unicode. Older Bangla PDFs (Bijoy, SutonnyMJ) "
            "need to be converted to Unicode first."
        )


def extract_pages(data: bytes, language: str = "en") -> list[Page]:
    """The cleaned text of every page. Blocking and CPU-bound: call it in a thread."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentUnreadable("This PDF is password protected. Remove the password and add it again.")
        if len(reader.pages) == 0:
            raise DocumentUnreadable("This PDF has no pages.")
        if len(reader.pages) > MAX_PAGES:
            raise DocumentUnreadable(
                f"This PDF has {len(reader.pages)} pages; the limit is {MAX_PAGES}. Split it into parts and add each one."
            )
        pages = [Page(number, clean_text(page.extract_text() or "")) for number, page in enumerate(reader.pages, 1)]
    except DocumentUnreadable:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, OSError) as error:
        # pypdf raises its own errors for damaged files, and sometimes a plain KeyError or ValueError from inside one.
        log.warning("PDF could not be read (%s): %s", type(error).__name__, error)
        raise DocumentUnreadable("This file could not be read as a PDF. It may be damaged.") from error
    check_text(pages, language)
    return strip_page_furniture(pages)
