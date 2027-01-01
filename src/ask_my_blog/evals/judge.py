"""A model that grades one-article answers, and a test that compares its grades with checked grades."""

import argparse
import datetime
import json
import time
from collections.abc import Sequence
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
    FOLLOW_UP_RULES,
    AnswerError,
    article_element,
    cost_usd,
    explain,
    load_snapshot,
    model_settings,
    run_agent,
)
from ask_my_blog.articles import Article
from ask_my_blog.evals.version import git_version

CHECKED_GRADES = Path("evals/judge_grades.json")
RESULTS = Path("results")
GRADE_WORDS = {"pass": "good", "fail": "bad"}
GRADERS = {
    "author": "the author",
    "claude, checked by the author": "Claude, checked by the author",
    "claude": "Claude",
}

JUDGE_INSTRUCTIONS = """\
You check answers for learnitmyway.com, a blog by one author, David. A reader had the article below open \
and asked a question about it. A model answered. Decide if the author can show this answer to readers.

Compare the answer with the article, not with your own knowledge. The answer must not mislead the reader, \
and it must be useful to the reader who asked.

Work in this order:
1. Compare each claim in the answer with the article, also claims about the author and conclusions at the end. \
List each claim that no sentence in the article supports.
2. Read every section of the article, and find the parts that are about the question. \
List each main point that the answer leaves out.
3. Decide if a problem in your lists, or another problem below, is a reason to fail.

Give "fail" if the answer does one of these:
- It says something that the article contradicts.
- It makes a claim that matters to the reader and that the article does not support. For example, it turns \
what the author did once into a promise for everyone, or it says that something is impossible when \
the article only does not mention it.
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


CHAT_INSTRUCTIONS = f"""\
{FOLLOW_UP_RULES} The earlier questions and answers are in <earlier> elements. \
Grade only the last answer, in the <answer> element."""


class Grade(BaseModel):
    # The grade is last, so that the model compares the answer with the article before it decides.
    unsupported: list[str] = Field(description="The claims in the answer that no sentence in the article supports")
    missing: list[str] = Field(description="The main points about the question that are in the article but not in the answer")
    reason: str = Field(description="One or two short sentences: the most important problem, or why there is none")
    grade: Literal["pass", "fail"]


def build_judge(model: str = DEFAULT_MODEL, effort: str | None = None, max_tokens: int = DEFAULT_MAX_TOKENS) -> Agent:
    """The judge. `grade_answer` gives it the instructions with the article."""
    # Each article has more than one answer to grade: cache the article, not the answer.
    settings: ModelSettings = {**model_settings(model, effort, max_tokens), "cache": {"messages": False}}
    return Agent(model, output_type=Grade, model_settings=settings, defer_model_check=True)


def grade_answer(
    judge: Agent, article: Article, question: str, answer: str, earlier: Sequence[tuple[str, str]] = ()
) -> tuple[Grade, float | None]:
    """The grade, and its cost in USD if the price of the model is known.

    `earlier` has the earlier (question, answer) pairs of the chat, the oldest first.
    """
    instructions = [JUDGE_INSTRUCTIONS, article_element(article)]
    if earlier:
        instructions.append(CHAT_INSTRUCTIONS)
    prompt = [f"<earlier>\nReader: {q}\n\nAnswer: {a}\n</earlier>" for q, a in earlier]
    prompt += [f"<question>\n{question}\n</question>", f"<answer>\n{answer}\n</answer>"]
    result = run_agent(judge, "\n\n".join(prompt), instructions="\n\n".join(instructions))
    return result.output, cost_usd(result.all_messages())


def grade_all(judge: Agent, articles: list[Article], rows: list[dict], model: str, progress=print) -> list[dict]:
    """The rows with the judge's grades. A row that the judge could not grade has "error" and no "judge_grade"."""
    by_url = {a.url: a for a in articles}
    graded = []
    for row in rows:
        start = time.perf_counter()
        try:
            result, cost = grade_answer(judge, by_url[row["article"]], row["question"], row["answer"])
        except CLI_ERRORS as error:
            # An error like this on the first answer, such as no AWS login, stops all the other grades too.
            if not graded and not isinstance(error, AnswerError):
                raise
            message = explain(error, model)
            progress(f"{row['id']}. no grade: {message}")
            graded.append({**row, "error": message})
            continue
        progress(f"{row['id']}. {time.perf_counter() - start:5.1f} s  expected {row['grade']}, judge {result.grade}")
        graded.append({
            **row,
            "judge_grade": result.grade,
            "judge_reason": result.reason,
            "judge_unsupported": result.unsupported,
            "judge_missing": result.missing,
            "cost_usd": cost,
        })
    return graded


def problem_list(label: str, problems: list[str]) -> list[str]:
    return [f"**{label}:**", "", *(f"- {p}" for p in problems), ""] if problems else []


def judge_lines(row: dict) -> list[str]:
    """The judge's grade of one answer, for a report."""
    return [
        f"**Judge's grade: {GRADE_WORDS[row['judge_grade']]}.** Reason: {row['judge_reason']}",
        "",
        *problem_list("The judge says this is not in the article", row["judge_unsupported"]),
        *problem_list("The judge says the answer leaves this out", row["judge_missing"]),
    ]


def total_cost(costs: list[float | None]) -> str:
    known = [c for c in costs if c is not None]
    if not known:
        return "Total cost: unknown, because we have no price for this model."
    missing = len(costs) - len(known)
    return f"Total cost: ${sum(known):.4f}." + (f" It does not include {missing} of {len(costs)} grades, because we have no price for them." if missing else "")


def by_author(row: dict) -> bool:
    return row["graded_by"] != "claude"


def agreement(rows: list[dict]) -> str:
    """How often the judge agrees, for bad and good answers apart: a judge that passes everything must not look good."""
    lines = []
    for grade, name in (("fail", "Bad answers that the judge graded bad"), ("pass", "Good answers that the judge graded good")):
        expected = [r for r in rows if r["grade"] == grade]
        if expected:
            lines.append(f"- {name}: {sum(r['judge_grade'] == grade for r in expected)}/{len(expected)}")
    return "\n".join(lines)


def how_to_read(rows: list[dict]) -> str:
    checked = sum(by_author(r) for r in rows)
    bad = [r for r in rows if by_author(r) and r["grade"] == "fail" and "judge_grade" in r]
    found = sum(r["judge_grade"] == "fail" for r in bad)
    return f"""\
## How to read this report

This report tests the judge. The judge is a model that reads an answer and says if it is good or bad.

1. A model answered questions about articles. We saved {len(rows)} of these answers.
2. Claude or the author gave each answer the correct grade. The author graded or checked {checked} of them. Nobody checked Claude's grade for the other {len(rows) - checked}.
3. The judge graded the same answers. It did not see the correct grades.

The numbers below show how often the judge gave the correct grade. For example, "Bad answers that the judge graded bad: {found}/{len(bad)}" means: {len(bad)} answers are bad, and the judge found {found} of them.

"Answers where the judge was wrong" shows each answer where the judge did not give the correct grade. Each one has:

- **Question:** the question of the reader.
- **Answer:** the answer that was graded.
- **Correct grade:** the grade from the author or Claude, and the reason.
- **Judge's grade:** the grade from the judge, and the reason.
- **The judge says this is not in the article:** something in the answer that the judge did not find in the article.
- **The judge says the answer leaves this out:** something in the article that the judge did not find in the answer.

The judge can list a problem and still give the grade "good". The judge can also be wrong about a problem."""


def report_markdown(rows: list[dict], model: str, effort: str | None, commit: str | None, note: str | None) -> str:
    graded = [r for r in rows if "judge_grade" in r]
    no_grade = [r for r in rows if "judge_grade" not in r]
    author = [r for r in graded if by_author(r)]
    claude = [r for r in graded if not by_author(r)]
    lines = [
        f"# Judge test: {model}, effort {effort or 'default'}",
        "",
        f"Note: {note or 'none'}",
        "",
        f"Commit: {commit or 'unknown'}",
        "",
        how_to_read(rows),
        "",
        "## Grades that the author made or checked",
        "",
        agreement(author),
        "",
        "## Grades that only Claude made",
        "",
        agreement(claude),
        "",
        total_cost([r["cost_usd"] for r in graded]),
        "",
    ]
    if no_grade:
        lines += [
            "## Answers without a grade",
            "",
            "The judge gave an error for these answers. The numbers and the cost above do not include them.",
            "",
            *(f"- **{r['id']}** ({r['question']}): {r['error']}" for r in no_grade),
            "",
        ]
    lines += [
        "## Answers where the judge was wrong",
        "",
    ]
    different = [r for r in graded if r["judge_grade"] != r["grade"]]
    for r in different:
        lines += [
            f"### {r['id']}",
            "",
            f"**Question:** {r['question']}",
            "",
            "**Answer:**",
            "",
            *(f"> {line}".rstrip() for line in r["answer"].splitlines()),
            "",
            f"**Correct grade: {GRADE_WORDS[r['grade']]}** (given by {GRADERS[r['graded_by']]}). Reason: {r['reason'] or 'none'}",
            "",
            *judge_lines(r),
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
    rows = json.loads(CHECKED_GRADES.read_text(encoding="utf-8"))
    try:
        rows = grade_all(build_judge(args.model, args.effort, args.max_tokens), articles, rows, args.model)
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None

    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    base = RESULTS / f"judge-{stamp}"
    run_info = {"note": args.note, "commit": commit, "model": args.model, "effort": args.effort, "rows": rows}
    base.with_suffix(".json").write_text(json.dumps(run_info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(report_markdown(rows, args.model, args.effort, commit, args.note), encoding="utf-8")
    print(agreement([r for r in rows if by_author(r) and "judge_grade" in r]))
    print(f"Wrote {base}.json and {base}.md")
