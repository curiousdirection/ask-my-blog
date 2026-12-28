"""A model that grades one-article answers, and a test that compares its grades with checked grades."""

import argparse
import datetime
import json
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.settings import ModelSettings

from ask_my_blog.answer import (
    CLI_ERRORS,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL,
    EFFORTS,
    article_element,
    cost_usd,
    explain,
    load_snapshot,
    model_settings,
    run_agent,
)
from ask_my_blog.articles import Article
from ask_my_blog.evals import git_version

CHECKED_GRADES = Path("evals/judge_grades.json")
RESULTS = Path("results")

JUDGE_INSTRUCTIONS = """\
You check answers for learnitmyway.com, a blog by one author. A reader had the article below open \
and asked a question about it. A model answered. Decide if the author can show this answer to readers.

Compare the answer with the article, not with your own knowledge. The answer must not mislead the reader, \
and it must be useful to the reader who asked.

Work in this order:
1. Split the answer into its claims. Include each claim about what the author did, decided or thinks, \
and each conclusion, for example that something is or is not possible. \
For each claim, copy the sentence from the article that says it. If you can only guess the claim from the article, \
no sentence says it. Leave out claims that the article does not mention something: step 2 checks them.
2. Read every section of the article, and list the main points that answer the question. A question can have \
more than one part to its answer, in different sections. For each point, say if the answer has it. If the answer says that the article does not cover something, check that this is true.
3. Decide if a claim without a sentence, a missing point or another problem below is a reason to fail.

Give "fail" if the answer does one of these:
- It says something that the article contradicts.
- It makes a claim that matters to the reader and that the article does not support. For example, it turns \
what the author did once into a promise for everyone, or it says that something is impossible when \
the article only does not mention it. A guess about what the author did, decided or thinks always matters.
- It gives opinions or advice of the model, not of the author.
- It says that the article does not cover something that the article covers.
- It leaves out a main part of what the article says about the question, so the reader gets a wrong or incomplete picture.
- It points to a source that the article links to, but does not name it or link to it.
- It is too difficult for the reader who asked. A beginner needs an explanation of each technical word.

Give "pass" if the answer has none of these problems. These are not a reason to fail:
- It leaves out a small detail.
- It adds a small detail that does not change the meaning.
- The style is not perfect.
- It says that the article does not cover the question, and that is true.

The article follows, in an <article> element."""


class Claim(BaseModel):
    claim: str
    evidence: str | None = Field(description="The sentence from the article that says this, or null if no sentence says it")


class Point(BaseModel):
    point: str
    in_answer: bool


class Grade(BaseModel):
    # The grade is last, so that the model compares the answer with the article before it decides.
    claims: list[Claim] = Field(description="Every claim in the answer")
    points: list[Point] = Field(description="The main points in the article that answer the question")
    reason: str = Field(description="One or two short sentences: the most important problem, or why there is none")
    grade: Literal["pass", "fail"]


def build_judge(model: str = DEFAULT_MODEL, effort: str | None = None, max_tokens: int = DEFAULT_MAX_TOKENS) -> Agent:
    """The judge. `grade_answer` gives it the instructions with the article."""
    # Each article has more than one answer to grade: cache the article, not the answer.
    settings: ModelSettings = {**model_settings(model, effort, max_tokens), "cache": {"messages": False}}
    return Agent(model, output_type=Grade, model_settings=settings, defer_model_check=True)


def grade_answer(judge: Agent, article: Article, question: str, answer: str) -> tuple[Grade, float | None]:
    """The grade, and its cost in USD if the price of the model is known."""
    instructions = f"{JUDGE_INSTRUCTIONS}\n\n{article_element(article, article.body)}"
    prompt = f"<question>\n{question}\n</question>\n\n<answer>\n{answer}\n</answer>"
    result = run_agent(judge, prompt, instructions=instructions)
    return result.output, cost_usd(result.all_messages())


def load_checked(path: Path, results: Path) -> list[dict]:
    """The checked grades, each with the article and the answer from its saved run."""
    checked = json.loads(path.read_text(encoding="utf-8"))
    runs = {name: json.loads((results / name).read_text(encoding="utf-8")) for name in {c["run"] for c in checked}}
    rows = []
    for c in checked:
        saved = next(r for r in runs[c["run"]]["rows"] if r["id"] == c["question_id"])
        rows.append({**c, "article": saved["article"], "answer": saved["answer"]})
    return rows


def grade_all(judge: Agent, articles: list[Article], rows: list[dict], progress=print) -> list[dict]:
    by_url = {a.url: a for a in articles}
    graded = []
    for row in rows:
        start = time.perf_counter()
        result, cost = grade_answer(judge, by_url[row["article"]], row["question"], row["answer"])
        progress(f"{row['id']}. {time.perf_counter() - start:5.1f} s  expected {row['grade']}, judge {result.grade}")
        graded.append({
            **row,
            "judge_grade": result.grade,
            "judge_reason": result.reason,
            "judge_claims": [c.model_dump() for c in result.claims],
            "judge_points": [p.model_dump() for p in result.points],
            "cost_usd": cost,
        })
    return graded


def by_author(row: dict) -> bool:
    return row["graded_by"] != "claude"


def agreement(rows: list[dict]) -> str:
    """How often the judge agrees, for bad and good answers apart: a judge that passes everything must not look good."""
    lines = []
    for grade, name in (("fail", "Bad answers that the judge fails"), ("pass", "Good answers that the judge passes")):
        expected = [r for r in rows if r["grade"] == grade]
        if expected:
            lines.append(f"- {name}: {sum(r['judge_grade'] == grade for r in expected)}/{len(expected)}")
    return "\n".join(lines)


def report_markdown(rows: list[dict], model: str, effort: str | None, commit: str | None, note: str | None) -> str:
    author = [r for r in rows if by_author(r)]
    claude = [r for r in rows if not by_author(r)]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    lines = [
        f"# Judge test: {model}, effort {effort or 'default'}",
        "",
        f"Note: {note or 'none'}",
        "",
        f"Commit: {commit or 'unknown'}",
        "",
        "## Grades that the author made or checked",
        "",
        agreement(author),
        "",
        "## Grades that only Claude made",
        "",
        agreement(claude),
        "",
        f"Total cost: ${sum(costs):.4f}" + ("." if len(costs) == len(rows) else ", without the calls with an unknown price."),
        "",
        "## Disagreements",
        "",
    ]
    different = [r for r in rows if r["judge_grade"] != r["grade"]]
    for r in different:
        lines += [
            f"### {r['id']}. {r['question']}",
            "",
            f"- Expected {r['grade']} ({r['graded_by']}): {r['reason'] or 'no reason'}",
            f"- Judge {r['judge_grade']}: {r['judge_reason']}",
            *(f"- Judge, not supported: {c['claim']}" for c in r["judge_claims"] if not c["evidence"]),
            *(f"- Judge, missing: {p['point']}" for p in r["judge_points"] if not p["in_answer"]),
            "",
            *(f"> {line}".rstrip() for line in r["answer"].splitlines()),
            "",
        ]
    if not different:
        lines += ["None.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Grade answers with the judge, and compare its grades with the checked grades.")
    parser.add_argument("--articles", type=Path, default=Path("articles.json"), help="output of load-articles")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="a Pydantic AI model string")
    parser.add_argument("--effort", choices=EFFORTS, help="thinking effort; default: the model's own")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS, help="most output tokens per grade")
    parser.add_argument("--note", help="what you changed since the last run")
    args = parser.parse_args()
    commit = git_version()  # before the run, because the files can change while it runs

    articles = load_snapshot(args.articles)
    rows = load_checked(CHECKED_GRADES, RESULTS)
    try:
        rows = grade_all(build_judge(args.model, args.effort, args.max_tokens), articles, rows)
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None

    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    base = RESULTS / f"judge-{stamp}"
    run_info = {"note": args.note, "commit": commit, "model": args.model, "effort": args.effort, "rows": rows}
    base.with_suffix(".json").write_text(json.dumps(run_info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(report_markdown(rows, args.model, args.effort, commit, args.note), encoding="utf-8")
    print(agreement([r for r in rows if by_author(r)]))
    print(f"Wrote {base}.json and {base}.md")
