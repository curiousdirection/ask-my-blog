"""Run the starter questions and record each answer, its cost and its time."""

import argparse
import datetime
import json
import statistics
from dataclasses import asdict
from pathlib import Path

from ask_my_blog.answer import (
    CLI_ERRORS,
    DEFAULT_TOP,
    Answer,
    add_model_arguments,
    ask,
    explain,
    format_answer,
    load_snapshot,
    prepare,
)
from ask_my_blog.knowledge_base import KnowledgeBase

DEFAULT_QUESTIONS = Path("evals/starter_questions.json")


def sources_match(answer: Answer, expected: list[str]) -> bool:
    """True when the answer cites every expected article, or none when none are expected."""
    cited = {a.url for a in answer.sources}
    if not expected:
        return not cited
    return set(expected) <= cited


def search_found(answer: Answer, expected: list[str]) -> bool | None:
    """True when the search found every expected article.

    None when there was no search (one-prompt) or no article is expected.
    """
    if answer.searched is None or not expected:
        return None
    return set(expected) <= {a.url for a in answer.searched}


def yes_no(value: bool | None) -> str:
    return "n/a" if value is None else "yes" if value else "no"


def report_markdown(
    rows: list[dict], model: str, effort: str | None, version: str = "one-prompt", top: int = DEFAULT_TOP
) -> str:
    searches = version == "knowledge-base"
    heading = f"# {version.capitalize()} run: {model}, effort {effort or 'default'}"
    lines = [
        f"{heading}, top {top}" if searches else heading,
        "",
        "| # | Question |" + (" Search found |" if searches else "") + " Sources match | Time (s) | Cost (USD) |",
        "| --: | --- |" + (" --- |" if searches else "") + " --- | --: | --: |",
    ]
    for r in rows:
        cost = f"{r['cost_usd']:.4f}" if r["cost_usd"] is not None else "?"
        found = f" {yes_no(r['search_found'])} |" if searches else ""
        lines.append(
            f"| {r['id']} | {r['question']} |{found} {yes_no(r['sources_match'])} "
            f"| {r['seconds']:.1f} | {cost} |"
        )

    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    seconds = [r["seconds"] for r in rows]
    matched = sum(r["sources_match"] for r in rows)
    if searches:
        found = [r["search_found"] for r in rows if r["search_found"] is not None]
        lines += ["", f"Search found all expected articles: {sum(found)}/{len(found)}."]
    lines += [
        "",
        f"Sources match: {matched}/{len(rows)}. "
        f"Total cost: ${sum(costs):.4f}. "
        f"Median time: {statistics.median(seconds):.1f} s.",
        "",
    ]
    for r in rows:
        lines += [
            f"## {r['id']}. {r['question']}",
            "",
            f"A good answer: {r['good_answer']}",
            "",
            r["formatted"],
            "",
        ]
    return "\n".join(lines)


def run(
    agent,
    articles,
    questions,
    progress=print,
    knowledge_base: KnowledgeBase | None = None,
    top: int = DEFAULT_TOP,
) -> list[dict]:
    rows = []
    for q in questions:
        answer = ask(agent, articles, q["question"], knowledge_base, top)
        match = sources_match(answer, q["expected_sources"])
        found = search_found(answer, q["expected_sources"])
        searched = f"  search found: {yes_no(found)}" if knowledge_base else ""
        progress(f"{q['id']:>2}. {answer.seconds:5.1f} s{searched}  sources match: {yes_no(match)}")
        rows.append({
            "id": q["id"],
            "question": q["question"],
            "good_answer": q["good_answer"],
            "expected_sources": q["expected_sources"],
            "answer": answer.text,
            "sources": [a.url for a in answer.sources],
            "sources_match": match,
            "searched": None if answer.searched is None else [a.url for a in answer.searched],
            "search_found": found,
            "model": answer.model,
            "usage": asdict(answer.usage),
            "cost_usd": answer.cost_usd,
            "seconds": round(answer.seconds, 2),
            "formatted": format_answer(answer),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the starter questions.")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--out-dir", type=Path, default=Path("results"))
    add_model_arguments(parser)
    args = parser.parse_args()

    articles = load_snapshot(args.articles)
    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    agent, knowledge_base = prepare(args, articles)
    try:
        rows = run(agent, articles, questions, knowledge_base=knowledge_base, top=args.top)
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None

    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = args.out_dir / f"{args.version}-{stamp}"
    run_info = {"version": args.version, "model": args.model, "effort": args.effort, "articles": len(articles)}
    if knowledge_base:
        run_info["top"] = args.top
    run_info["rows"] = rows
    base.with_suffix(".json").write_text(json.dumps(run_info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(report_markdown(rows, args.model, args.effort, args.version, args.top), encoding="utf-8")
    print(f"Wrote {base}.json and {base}.md")
