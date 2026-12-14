"""Stage 0 of document search: does it find the right page? Run from server/, with your documents already added:

    python -m scripts.docs_eval --questions my_questions.json             # search only: one embedding call per question
    python -m scripts.docs_eval --questions my_questions.json --answers   # also write the answers (uses Gemini)

Copy scripts/docs_eval_questions.json (an example of the format) and replace its questions with yours.

You write the questions, because you know what the documents say. Each one names the document and page that holds the
answer; the script reports whether search puts that page in the top results. It needs GEMINI_API_KEY and the database
of server/.env, and it prints a table of how the result would change with a stricter or looser DOCS_MIN_SIMILARITY, so
you can pick the value from your own questions instead of guessing.

Question file (JSON): a list of
    { "id": "q1", "kind": "lookup" | "multi_step" | "overview" | "none", "question": "...",
      "expect": [ { "title": "part of a document title", "pages": [14] } ] }
`kind` is only a label for the report. "none" means the documents do not answer it, so nothing should be found.
A multi_step question lists every source it needs; it counts as found only when all of them are in the results.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from app.repositories.documents import DocumentsRepository, Hit
from app.services.doc_tags import TagMatcher

THRESHOLDS = (0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60)
TOP = 8


@dataclass(frozen=True)
class Source:
    title: str  # part of a document's title, any case
    pages: tuple[int, ...] = ()  # the pages that hold the answer; empty means any page of that document


@dataclass(frozen=True)
class Question:
    id: str
    kind: str
    text: str
    expect: tuple[Source, ...]


def load_questions(raw: list[dict]) -> list[Question]:
    questions = []
    for item in raw:
        expect = tuple(Source(e["title"], tuple(e.get("pages", ()))) for e in item.get("expect", []))
        kind = item.get("kind", "lookup")
        if kind != "none" and not expect:
            raise ValueError(f'Question {item.get("id")!r} needs an `expect` list (or kind "none").')
        questions.append(Question(item["id"], kind, item["question"], expect))
    return questions


def covers(hit: Hit, source: Source) -> bool:
    """Is this passage from the expected document and, if pages are named, does it include one of them?"""
    if source.title.lower() not in hit.title.lower():
        return False
    return not source.pages or any(hit.page_start <= page <= hit.page_end for page in source.pages)


def found_share(hits: list[Hit], question: Question) -> float:
    """The share of the expected sources that appear in the hits: 1.0 means all of them were found."""
    if not question.expect:
        return 1.0 if not hits else 0.0  # a question the documents cannot answer: finding nothing is right
    return sum(any(covers(hit, source) for hit in hits) for source in question.expect) / len(question.expect)


def at_threshold(raw: list[Hit], threshold: float) -> list[Hit]:
    return [hit for hit in raw if hit.similarity >= threshold][:TOP]


def report(
    results: dict[str, list[tuple[Question, list[Hit]]]], threshold: float
) -> dict[str, tuple[int, float, float]]:
    """Per kind: how many questions, the average share of sources found, and the share found completely."""
    out = {}
    for kind, rows in results.items():
        shares = [found_share(at_threshold(raw, threshold), question) for question, raw in rows]
        out[kind] = (len(rows), sum(shares) / len(shares), sum(s == 1.0 for s in shares) / len(shares))
    return out


def citations_exist(rows: list[dict | None]) -> float:
    """The share of citations that point at a passage that is really in the database (1.0 is the only good value)."""
    checked = [row for row in rows if row is not None]
    return sum(row["exists"] for row in checked) / len(checked) if checked else 1.0


async def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Does document search find the right page?")
    parser.add_argument("--questions", required=True, type=Path)
    parser.add_argument(
        "--answers", action="store_true", help="also write each answer with Gemini and check its citations"
    )
    parser.add_argument(
        "--pause", type=float, default=1.0, help="seconds between questions, to stay inside the free quota"
    )
    args = parser.parse_args(argv)

    from app.core.config import get_settings
    from app.db.pool import create_pool
    from app.integrations.embeddings import GeminiEmbedder
    from app.integrations.gemini_docs import GeminiDocumentAnswerer
    from app.integrations.storage import DiskStorage
    from app.services.documents import DocumentsService

    settings = get_settings()
    embedder = GeminiEmbedder.from_settings(settings)
    if embedder is None:
        print("GEMINI_API_KEY is not set in server/.env.")
        return 2
    questions = load_questions(json.loads(args.questions.read_text(encoding="utf-8")))
    pool = await create_pool(settings, max_size=2)
    service = DocumentsService(
        pool, DiskStorage(settings.storage_dir), embedder,
        GeminiDocumentAnswerer.from_settings(settings) if args.answers else None,
        min_similarity=settings.docs_min_similarity,
        graph_enabled=settings.docs_graph_enabled, graph_hops=settings.docs_graph_hops,
        graph_extra=settings.docs_graph_extra,
    )  # fmt: skip
    results: dict[str, list[tuple[Question, list[Hit]]]] = defaultdict(list)
    answers_ok: list[dict | None] = []
    wrong_none = 0
    graph_gain = 0.0
    try:
        for question in questions:
            vector = await asyncio.to_thread(embedder.embed_query, question.text)
            async with pool.acquire() as connection:
                repo = DocumentsRepository(connection)
                named = TagMatcher(await repo.entities()).match(question.text)  # the same tags the server would use
                raw = await repo.search(vector, question.text, limit=TOP + 12, entity_ids=list(named))
                kept = at_threshold(raw, settings.docs_min_similarity)
                linked = []
                if settings.docs_graph_enabled and kept:
                    linked = await repo.graph_expand(
                        [h.chunk_id for h in kept],
                        vector,
                        hops=settings.docs_graph_hops,
                        limit=settings.docs_graph_extra,
                    )
            results[question.kind].append((question, raw))
            top = f"{raw[0].similarity:.2f}" if raw else "-"
            share = found_share(kept, question)
            line = f"{question.id:<6} {question.kind:<10} top similarity {top}  found {share:.0%}"
            if settings.docs_graph_enabled:
                with_graph = found_share(kept + linked, question)
                graph_gain += with_graph - share
                line += f"  with graph {with_graph:.0%}"
            print(f"{line}  {question.text[:60]}")
            if args.answers:
                answer = await service.answer(question.text)
                if question.kind == "none" and answer.found:
                    wrong_none += 1
                for citation in answer.citations:
                    async with pool.acquire() as connection:
                        exists = await connection.fetchval(
                            "select true from document_chunks where id = $1 and page_start = $2 and page_end = $3",
                            citation.chunk_id, citation.page_start, citation.page_end,
                        )  # fmt: skip
                    answers_ok.append({"exists": bool(exists)})
            await asyncio.sleep(args.pause)
    finally:
        await pool.close()

    print("\nWhat each minimum similarity would give (the server uses DOCS_MIN_SIMILARITY):")
    print(f"{'min':>5}  " + "  ".join(f"{kind:<22}" for kind in results))
    for threshold in THRESHOLDS:
        cells = [
            f"{n:>2} q, {avg:>4.0%} avg, {full:>4.0%} full" for n, avg, full in report(results, threshold).values()
        ]
        print(f"{threshold:>5.2f}  " + "  ".join(f"{cell:<22}" for cell in cells))
    if settings.docs_graph_enabled:
        print(f"\nThe graph added {graph_gain:+.2f} found-questions in total over search alone.")
    if args.answers:
        print(f"\nCitations that point at a real passage: {citations_exist(answers_ok):.0%} (must be 100%)")
        print(f"Questions with no answer in the documents that were answered anyway: {wrong_none}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
