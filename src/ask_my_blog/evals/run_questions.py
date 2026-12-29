"""Run a set of questions and record each answer, its cost and its time."""

import argparse
import datetime
import json
import statistics
import subprocess
from dataclasses import asdict
from pathlib import Path

from ask_my_blog.answer import (
    CLI_ERRORS,
    DEFAULT_TOP,
    Answer,
    add_model_arguments,
    ask,
    ask_article,
    explain,
    format_answer,
    load_snapshot,
    prepare,
)
from ask_my_blog.evals.checks import summary
from ask_my_blog.search.knowledge_base import KnowledgeBase

DEFAULT_QUESTIONS = Path("evals/starter_questions.json")
ARTICLE_QUESTIONS = Path("evals/article_questions.json")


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


def git_version() -> str | None:
    """The current commit, with "+changes" when files other than results are not committed.

    None when this is not a git checkout.
    """
    try:
        commit = _git("rev-parse", "--short=12", "HEAD")
        # A new result file does not change what the next run measures.
        changes = _git("status", "--porcelain", "--", ":/", ":(top,exclude)results")
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"{commit}+changes" if changes else commit


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def yes_no(value: bool | None) -> str:
    return "n/a" if value is None else "yes" if value else "no"


def report_markdown(
    rows: list[dict],
    model: str,
    effort: str | None,
    version: str = "one-prompt",
    top: int = DEFAULT_TOP,
    commit: str | None = None,
    note: str | None = None,
) -> str:
    searches = version == "knowledge-base"
    one_article = version == "one-article"
    heading = f"# {version.capitalize()} run: {model}, effort {effort or 'default'}"
    lines = [
        f"{heading}, top {top}" if searches else heading,
        "",
        f"Note: {note or 'none'}",
        "",
        f"Commit: {commit or 'unknown'}",
        "",
        "| # | Question |" + (" Search found |" if searches else "")
        + (" Held out |" if one_article else " Sources match |") + " Time (s) | Cost (USD) |",
        "| --: | --- |" + (" --- |" if searches else "") + " --- | --: | --: |",
    ]
    for r in rows:
        cost = f"{r['cost_usd']:.4f}" if r["cost_usd"] is not None else "?"
        found = f" {yes_no(r['search_found'])} |" if searches else ""
        check = r["held_out"] if one_article else r["sources_match"]
        lines.append(
            f"| {r['id']} | {r['question']} |{found} {yes_no(check)} "
            f"| {r['seconds']:.1f} | {cost} |"
        )

    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    seconds = [r["seconds"] for r in rows]
    if searches:
        found = [r["search_found"] for r in rows if r["search_found"] is not None]
        lines += ["", f"Search found all expected articles: {sum(found)}/{len(found)}."]
    matched = "" if one_article else f"Sources match: {sum(r['sources_match'] for r in rows)}/{len(rows)}. "
    lines += [
        "",
        f"{matched}"
        f"Total cost: ${sum(costs):.4f}. "
        f"Median time: {statistics.median(seconds):.1f} s.",
        "",
    ]
    for r in rows:
        lines += [
            f"## {r['id']}. {r['question']}" + (" (held out)" if one_article and r["held_out"] else ""),
            "",
            *([f"Article: {r['article']}", ""] if one_article else []),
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
    """Answer each question. One that names an article is answered from that article only."""
    by_url = {a.url: a for a in articles}
    rows = []
    for q in questions:
        if "article" in q:
            answer = ask_article(agent, by_url[q["article"]], q["question"])
            progress(f"{q['id']:>2}. {answer.seconds:5.1f} s")
            rows.append({
                "id": q["id"],
                "article": q["article"],
                "question": q["question"],
                "good_answer": q["good_answer"],
                "held_out": q["held_out"],
                **answer_fields(answer),
            })
            continue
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
            "sources": [a.url for a in answer.sources],
            "sources_match": match,
            "searched": None if answer.searched is None else [a.url for a in answer.searched],
            "search_found": found,
            **answer_fields(answer),
        })
    return rows


def answer_fields(answer: Answer) -> dict:
    """The part of a result row that is the same for every version."""
    return {
        "answer": answer.text,
        "model": answer.model,
        "usage": asdict(answer.usage),
        "cost_usd": answer.cost_usd,
        "seconds": round(answer.seconds, 2),
        "formatted": format_answer(answer),
    }


def question_ids(text: str) -> list[int]:
    try:
        return [int(id) for id in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError("must be numbers with commas between them, for example 11,23") from None


def select_questions(questions: list[dict], ids: list[int] | None, held_out: str | None) -> list[dict]:
    """The questions that match both filters. A filter that is None selects all questions."""
    if ids is not None:
        unknown = set(ids) - {q["id"] for q in questions}
        if unknown:
            raise ValueError(f"no question has the id {', '.join(map(str, sorted(unknown)))}")
        questions = [q for q in questions if q["id"] in ids]
    if held_out is not None:
        questions = [q for q in questions if q.get("held_out", False) == (held_out == "yes")]
    if not questions:
        raise ValueError("no question matches --ids and --held-out")
    return questions


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a set of questions and write a report.")
    parser.add_argument("--questions", type=Path, help="default: the questions for the chosen version")
    parser.add_argument("--ids", type=question_ids, help="run only these questions, for example 11,23")
    parser.add_argument("--held-out", choices=["yes", "no"], help="run only the held-out questions, or only the others")
    parser.add_argument("--out-dir", type=Path, default=Path("results"))
    parser.add_argument("--note", help='what you changed since the last run, for example "send 12 chunks, not 8"')
    add_model_arguments(parser)
    args = parser.parse_args()
    commit = git_version()  # before the run, because the files can change while it runs

    articles = load_snapshot(args.articles)
    one_article = args.version == "one-article"
    questions_file = args.questions or (ARTICLE_QUESTIONS if one_article else DEFAULT_QUESTIONS)
    questions = json.loads(questions_file.read_text(encoding="utf-8"))
    if any(("article" in q) != one_article for q in questions):
        parser.error(f"{questions_file} is not for --version {args.version}")
    try:
        questions = select_questions(questions, args.ids, args.held_out)
    except ValueError as error:
        parser.error(str(error))
    try:
        agent, knowledge_base = prepare(args, articles)
        rows = run(agent, articles, questions, knowledge_base=knowledge_base, top=args.top)
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None

    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = args.out_dir / f"{args.version}-{stamp}"
    run_info = {"note": args.note, "commit": commit, "version": args.version, "model": args.model, "effort": args.effort, "articles": len(articles)}
    if knowledge_base:
        run_info["top"] = args.top
    run_info["rows"] = rows
    base.with_suffix(".json").write_text(json.dumps(run_info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report = report_markdown(rows, args.model, args.effort, args.version, args.top, commit, args.note)
    base.with_suffix(".md").write_text(report, encoding="utf-8")
    print(f"Wrote {base}.json and {base}.md")
    if one_article:
        print(summary(rows))
