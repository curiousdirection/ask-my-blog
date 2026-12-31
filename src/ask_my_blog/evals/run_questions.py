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
    add_model_arguments,
    ask_article,
    build_article_agent,
    explain,
    format_answer,
    load_snapshot,
)
from ask_my_blog.evals.checks import summary

ARTICLE_QUESTIONS = Path("evals/article_questions.json")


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


def report_markdown(
    rows: list[dict],
    model: str,
    effort: str | None,
    commit: str | None = None,
    note: str | None = None,
) -> str:
    lines = [
        f"# One-article run: {model}, effort {effort or 'default'}",
        "",
        f"Note: {note or 'none'}",
        "",
        f"Commit: {commit or 'unknown'}",
        "",
        "| # | Question | Held out | Time (s) | Cost (USD) |",
        "| --: | --- | --- | --: | --: |",
    ]
    for r in rows:
        cost = f"{r['cost_usd']:.4f}" if r["cost_usd"] is not None else "?"
        held_out = "yes" if r["held_out"] else "no"
        lines.append(f"| {r['id']} | {r['question']} | {held_out} | {r['seconds']:.1f} | {cost} |")

    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    seconds = [r["seconds"] for r in rows]
    lines += [
        "",
        f"Total cost: ${sum(costs):.4f}. "
        f"Median time: {statistics.median(seconds):.1f} s.",
        "",
    ]
    for r in rows:
        lines += [
            f"## {r['id']}. {r['question']}" + (" (held out)" if r["held_out"] else ""),
            "",
            f"Article: {r['article']}",
            "",
            f"A good answer: {r['good_answer']}",
            "",
            r["formatted"],
            "",
        ]
    return "\n".join(lines)


def run(agent, articles, questions, progress=print) -> list[dict]:
    """Answer each question from the article that it names."""
    by_url = {a.url: a for a in articles}
    rows = []
    for q in questions:
        answer = ask_article(agent, by_url[q["article"]], q["question"])
        progress(f"{q['id']:>2}. {answer.seconds:5.1f} s")
        rows.append({
            "id": q["id"],
            "article": q["article"],
            "question": q["question"],
            "good_answer": q["good_answer"],
            "held_out": q["held_out"],
            "answer": answer.text,
            "model": answer.model,
            "usage": asdict(answer.usage),
            "cost_usd": answer.cost_usd,
            "seconds": round(answer.seconds, 2),
            "formatted": format_answer(answer),
        })
    return rows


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
        questions = [q for q in questions if q["held_out"] == (held_out == "yes")]
    if not questions:
        raise ValueError("no question matches --ids and --held-out")
    return questions


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a set of questions and write a report.")
    parser.add_argument("--questions", type=Path, default=ARTICLE_QUESTIONS)
    parser.add_argument("--ids", type=question_ids, help="run only these questions, for example 11,23")
    parser.add_argument("--held-out", choices=["yes", "no"], help="run only the held-out questions, or only the others")
    parser.add_argument("--out-dir", type=Path, default=Path("results"))
    parser.add_argument("--note", help='what you changed since the last run, for example "shorter prompt"')
    add_model_arguments(parser)
    args = parser.parse_args()
    commit = git_version()  # before the run, because the files can change while it runs

    articles = load_snapshot(args.articles)
    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    try:
        questions = select_questions(questions, args.ids, args.held_out)
    except ValueError as error:
        parser.error(str(error))
    try:
        agent = build_article_agent(args.model, args.effort, args.max_tokens)
        rows = run(agent, articles, questions)
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None

    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = args.out_dir / f"one-article-{stamp}"
    run_info = {"note": args.note, "commit": commit, "version": "one-article", "model": args.model, "effort": args.effort, "articles": len(articles), "rows": rows}
    base.with_suffix(".json").write_text(json.dumps(run_info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report = report_markdown(rows, args.model, args.effort, commit, args.note)
    base.with_suffix(".md").write_text(report, encoding="utf-8")
    print(f"Wrote {base}.json and {base}.md")
    print(summary(rows))
