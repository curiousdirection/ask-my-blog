"""Measure the search alone, without the model: does it find the sections that answer each question?"""

import argparse
import datetime
import json
import statistics
from pathlib import Path

from ask_my_blog.answer import load_snapshot
from ask_my_blog.evals import DEFAULT_QUESTIONS, git_version
from ask_my_blog.knowledge_base import Chunk, KnowledgeBase

TOPS = [8, 12, 20]


def section(chunk: Chunk) -> tuple[str, str]:
    return chunk.article.url, chunk.heading_path


def count_found(chunks: list[Chunk], expected: set[tuple[str, str]]) -> int:
    found = {section(chunk) for chunk in chunks}
    return len(found & expected)


def count_words(chunks: list[Chunk]) -> int:
    return sum(len(chunk.text.split()) for chunk in chunks)


def first_expected_rank(chunks: list[Chunk], expected: set[tuple[str, str]]) -> int | None:
    """The position of the first expected section in the results. 1 is the best result."""
    for rank, chunk in enumerate(chunks, start=1):
        if section(chunk) in expected:
            return rank
    return None


def evaluate(knowledge_base: KnowledgeBase, questions: list[dict], tops: list[int]) -> list[dict]:
    """Search for each question and count how many of its expected sections the search finds.

    Skips questions without expected sections, such as "write me a poem about cats":
    the blog does not answer them, so there is nothing for the search to find.
    """
    rows = []
    for q in questions:
        expected = {(s["url"], s["section"]) for s in q["expected_sections"]}
        if not expected:
            continue
        chunks = knowledge_base.search(q["question"], max(tops))
        rows.append({
            "id": q["id"],
            "question": q["question"],
            "expected": len(expected),
            "first_rank": first_expected_rank(chunks, expected),
            "found": {top: count_found(chunks[:top], expected) for top in tops},
            "words": {top: count_words(chunks[:top]) for top in tops},
        })
    return rows


def recall(rows: list[dict], top: int) -> float:
    """How much of what we expected did the search find in its best `top` chunks?

    Example: question A finds 1 of 2 expected sections (50%) and question B finds 1 of 1 (100%).
    The recall is the average, 75%.
    """
    return statistics.mean(r["found"][top] / r["expected"] for r in rows)


def mean_reciprocal_rank(rows: list[dict]) -> float:
    """1 when the first expected section is always the best result, 0 when it is never found."""
    return statistics.mean(1 / r["first_rank"] if r["first_rank"] else 0 for r in rows)


def report_markdown(rows: list[dict], tops: list[int], commit: str | None = None, note: str | None = None) -> str:
    lines = [
        "# Search run",
        "",
        f"Note: {note or 'none'}",
        "",
        f"Commit: {commit or 'unknown'}",
        "",
        "| Chunks sent | Recall | Mean words sent |",
        "| --: | --: | --: |",
    ]
    for top in tops:
        words = statistics.mean(r["words"][top] for r in rows)
        lines.append(f"| {top} | {recall(rows, top):.0%} | {words:.0f} |")
    lines += [
        "",
        f"Mean reciprocal rank, in the best {max(tops)}: {mean_reciprocal_rank(rows):.2f}",
        "",
        "Expected sections found for each question:",
        "",
        "| # | Question | " + " | ".join(f"Best {top}" for top in tops) + " | First rank |",
        "| --: | --- |" + " --: |" * (len(tops) + 1),
    ]
    for r in rows:
        found = " | ".join(f"{r['found'][top]}/{r['expected']}" for top in tops)
        lines.append(f"| {r['id']} | {r['question']} | {found} | {r['first_rank'] or 'not found'} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the search without the model.")
    parser.add_argument("--note", help='what you changed since the last run, for example "index the excerpt"')
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--articles", type=Path, default=Path("articles.json"))
    parser.add_argument("--out-dir", type=Path, default=Path("results"))
    args = parser.parse_args()

    if not args.articles.exists():
        raise SystemExit(f"Error: {args.articles} does not exist. Run load-articles first.")
    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    rows = evaluate(KnowledgeBase(load_snapshot(args.articles)), questions, TOPS)
    if not rows:
        raise SystemExit(f"Error: no question in {args.questions} has expected sections.")
    report = report_markdown(rows, TOPS, git_version(), args.note)

    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    path = args.out_dir / f"search-{stamp}.md"
    path.write_text(report, encoding="utf-8")
    print(f"{report}\nWrote {path}")
