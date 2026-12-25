"""Stand-ins for what document search talks to, so its tests need no Gemini key and no network.

- `make_pdf` writes a real, tiny PDF (one font, plain text) that pypdf reads back, so the whole path from file bytes to
  passages runs for real.
- `BagOfWordsEmbedder` turns text into a 768-number vector from the words it contains: two texts that share words are
  close, texts that share none are not. That is enough to test ranking and thresholds, and it is deterministic.
- `ScriptedAnswerer` returns a prepared answer and records the passages it was shown.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence

from app.integrations.embeddings import DIMENSIONS, unit_length
from app.integrations.gemini_docs import DocAnswer, Passage
from app.integrations.gemini_graph import GraphPassage, RawRelation


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str]]) -> bytes:
    """A PDF with one page per list of lines, in Helvetica. Letters and digits only: that is all pypdf needs to read."""
    count = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(count))
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, lines in enumerate(pages):
        stream = "BT /F1 11 Tf 14 TL 50 780 Td " + " ".join(f"({_escape(line)}) Tj T*" for line in lines) + " ET"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 3 0 R >> >> >>".encode()
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream".encode())
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return bytes(out)


def sentences(topic: str, count: int) -> list[str]:
    """`count` lines of about 90 characters about `topic`, each different, so a PDF of them has real length."""
    return [
        f"Clause {i} of the {topic} text explains how the matter of {topic} is handled in practice."
        for i in range(count)
    ]


class BagOfWordsEmbedder:
    model = "fake-bag-of-words"

    def __init__(self) -> None:
        self.document_calls: list[list[str]] = []
        self.query_calls: list[str] = []

    @staticmethod
    def vector(text: str) -> list[float]:
        v = [0.0] * DIMENSIONS
        for word in re.findall(r"\w+", text.lower()):
            v[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIMENSIONS] += 1.0
        if not any(v):
            v[0] = 1.0
        return unit_length(v)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.document_calls.append(list(texts))
        return [self.vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        self.query_calls.append(text)
        return self.vector(text)


class ScriptedAnswerer:
    def __init__(self, answer: DocAnswer | None = None) -> None:
        self.reply = answer or DocAnswer(answer="The text says so [c1].", used=["c1"])
        self.seen: list[tuple[str, list[Passage]]] = []

    def answer(self, *, question: str, passages: Sequence[Passage]) -> DocAnswer:
        self.seen.append((question, list(passages)))
        return self.reply


class ScriptedGraph:
    """A graph extractor that returns prepared links for the passages that contain a given text, and records every
    batch of passages it was shown (so a test can check what would have gone to Gemini)."""

    def __init__(self, rules: Sequence[tuple[str, dict]], *, error: Exception | None = None):
        self.rules = list(rules)
        self.error = error
        self.seen: list[list[GraphPassage]] = []

    def extract(self, passages: Sequence[GraphPassage]) -> list[RawRelation]:
        self.seen.append(list(passages))
        if self.error:
            raise self.error
        return [
            RawRelation(passage=passage.label, **link)
            for passage in passages
            for needle, link in self.rules
            if needle in passage.text
        ]


def link(subject, predicate, obj, *, subject_kind="organisation", object_kind="concept") -> dict:
    return {
        "subject": subject, "subject_kind": subject_kind, "predicate": predicate,
        "object": obj, "object_kind": object_kind,
    }  # fmt: skip
