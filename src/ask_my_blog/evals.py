"""Run the starter questions and record each answer, its cost and its time."""

import argparse
import datetime
import json
import statistics
from dataclasses import asdict
from pathlib import Path

from ask_my_blog.answer import (
    CLI_ERRORS,
    Answer,
    add_model_arguments,
    ask,
    build_agent,
    explain,
    format_answer,
    load_snapshot,
)
from ask_my_blog.search import DEFAULT_TOP, SearchIndex

DEFAULT_QUESTIONS = Path("evals/starter_questions.json")


def sources_match(answer: Answer, expected: list[str]) -> bool:
    """True when the answer cites every expected article, or none when none are expected."""
    cited = {a.url for a in answer.sources}
    if not expected:
        return not cited
    return set(expected) <= cited


def search_found(answer: Answer, expected: list[str]) -> bool:
    """True when the search sent a part of every expected article to the model."""
    return set(expected) <= {a.url for a in answer.retrieved}


TITLES = {"search": "Search run", "all": "One-prompt run"}
FILE_PREFIXES = {"search": "search", "all": "one-prompt"}


def report_markdown(rows: list[dict], model: str, effort: str | None, mode: str = "search") -> str:
    search = mode == "search"
    lines = [
        f"# {TITLES[mode]}: {model}, effort {effort or 'default'}",
        "",
        "| # | Question |" + (" Search found |" if search else "") + " Sources match | Time (s) | Cost (USD) |",
        "| --: | --- |" + (" --- |" if search else "") + " --- | --: | --: |",
    ]
    for r in rows:
        cost = f"{r['cost_usd']:.4f}" if r["cost_usd"] is not None else "?"
        match = "yes" if r["sources_match"] else "no"
        found = (" yes |" if r["search_found"] else " no |") if search else ""
        lines.append(f"| {r['id']} | {r['question']} |{found} {match} | {r['seconds']:.1f} | {cost} |")

    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    seconds = [r["seconds"] for r in rows]
    matched = sum(r["sources_match"] for r in rows)
    found = f"Search found: {sum(r['search_found'] for r in rows)}/{len(rows)}. " if search else ""
    lines += [
        "",
        found + f"Sources match: {matched}/{len(rows)}. "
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


def run(agent, articles, questions, index=None, top=DEFAULT_TOP, progress=print) -> list[dict]:
    rows = []
    for q in questions:
        answer = ask(agent, articles, q["question"], index, top)
        match = sources_match(answer, q["expected_sources"])
        found = search_found(answer, q["expected_sources"])
        searched = f"search found: {'yes' if found else 'no '}  " if index else ""
        progress(f"{q['id']:>2}. {answer.seconds:5.1f} s  {searched}sources match: {'yes' if match else 'no'}")
        rows.append({
            "id": q["id"],
            "question": q["question"],
            "good_answer": q["good_answer"],
            "expected_sources": q["expected_sources"],
            "answer": answer.text,
            "sources": [a.url for a in answer.sources],
            "sources_match": match,
            "retrieved": [a.url for a in answer.retrieved],
            "search_found": found if index else None,
            "model": answer.model,
            "usage": asdict(answer.usage),
            "cost_usd": answer.cost_usd,
            "seconds": round(answer.seconds, 2),
            "formatted": format_answer(answer),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the starter questions and write a report.")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--out-dir", type=Path, default=Path("results"))
    add_model_arguments(parser)
    args = parser.parse_args()

    articles = load_snapshot(args.articles)
    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    try:
        agent = build_agent(articles, args.model, args.effort, args.max_tokens, args.mode)
        index = SearchIndex(articles) if args.mode == "search" else None
        rows = run(agent, articles, questions, index, args.top)
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None

    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = args.out_dir / f"{FILE_PREFIXES[args.mode]}-{stamp}"
    run_info = {
        "model": args.model,
        "effort": args.effort,
        "mode": args.mode,
        "top": args.top if index else None,
        "articles": len(articles),
        "rows": rows,
    }
    base.with_suffix(".json").write_text(json.dumps(run_info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(report_markdown(rows, args.model, args.effort, args.mode), encoding="utf-8")
    print(f"Wrote {base}.json and {base}.md")
