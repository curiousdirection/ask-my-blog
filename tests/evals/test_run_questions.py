import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from fakes import ARTICLES, CAREERS, GATSBY, article_agent

from ask_my_blog.articles import Article, load_articles
from ask_my_blog.evals.run_questions import (
    ARTICLE_QUESTIONS,
    git_version,
    report_markdown,
    run,
    select_questions,
)


def test_run_and_report():
    questions = [
        {"id": 1, "article": CAREERS.url, "question": "Why?", "good_answer": "a", "held_out": False},
        {"id": 2, "article": GATSBY.url, "question": "Speed?", "good_answer": "b", "held_out": True},
    ]
    seen = []
    rows = run(article_agent("Thesis.", "Not covered.", seen=seen), ARTICLES, questions, progress=lambda _: None)
    assert [CAREERS.body in messages[0].instructions for messages, _ in seen] == [True, False]
    report = report_markdown(rows, "m", None)
    assert report.startswith("# One-article run: m")
    assert "| 1 | Why? | no |" in report
    assert "## 2. Speed? (held out)" in report
    assert f"Article: {GATSBY.url}" in report
    assert "A good answer: b" in report


def test_report_shows_the_note_and_the_commit():
    row = {"id": 1, "question": "Why?", "good_answer": "a", "formatted": "b", "cost_usd": None,
           "seconds": 1.0, "article": CAREERS.url, "held_out": False}
    report = report_markdown([row], "m", None, commit="abc123", note="shorter prompt")
    assert "Note: shorter prompt" in report
    assert "Commit: abc123" in report


def test_git_version_shows_uncommitted_changes_but_ignores_results(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert git_version() is None

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

    git("init")
    git("commit", "--allow-empty", "-m", "first")
    commit = git_version()
    assert commit and "+" not in commit

    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "run.json").write_text("{}")
    assert git_version() == commit

    (tmp_path / "prompt.txt").write_text("new")
    assert git_version() == f"{commit}+changes"


def test_article_questions_are_well_formed():
    questions = json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8"))
    assert [q["id"] for q in questions] == list(range(1, 31))
    assert all(q["question"] and q["good_answer"] for q in questions)
    assert sum(q["held_out"] for q in questions) == 10


BLOG_CONTENT = os.environ.get("BLOG_CONTENT_DIR")


def section_paths(article: Article) -> set[str]:
    """The heading paths of an article, for example "Decisions > No Redis cache". "" is the text before the first heading."""
    paths = {""}
    headings: list[tuple[int, str]] = []
    in_code_block = False
    for line in article.body.splitlines():
        if line.startswith("```"):
            in_code_block = not in_code_block
        heading = re.match(r"(#{1,6})\s+(.*)", line)
        if heading and not in_code_block:
            level = len(heading[1])
            headings = [h for h in headings if h[0] < level] + [(level, heading[2].strip())]
            paths.add(" > ".join(title for _, title in headings))
    return paths


@pytest.mark.skipif(
    not BLOG_CONTENT and not os.environ.get("CI"),
    reason="BLOG_CONTENT_DIR is not set",
)
def test_article_questions_point_at_real_sections():
    assert BLOG_CONTENT, "BLOG_CONTENT_DIR must be set in CI"
    articles = load_articles(Path(BLOG_CONTENT))
    sections = {a.url: section_paths(a) for a in articles}
    for q in json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8")):
        assert set(q["sections"]) <= sections[q["article"]], q["id"]


QUESTIONS = [{"id": 1, "held_out": False}, {"id": 2, "held_out": True}, {"id": 3, "held_out": False}]


@pytest.mark.parametrize(
    ("ids", "held_out", "expected"),
    [
        (None, None, [1, 2, 3]),
        ([3, 1], None, [1, 3]),
        (None, "yes", [2]),
        (None, "no", [1, 3]),
        ([1, 2], "no", [1]),
    ],
)
def test_select_questions(ids, held_out, expected):
    assert [q["id"] for q in select_questions(QUESTIONS, ids, held_out)] == expected


def test_select_questions_rejects_an_unknown_id():
    with pytest.raises(ValueError, match="no question has the id 99"):
        select_questions(QUESTIONS, [1, 99], None)


def test_select_questions_rejects_filters_that_match_nothing():
    with pytest.raises(ValueError, match="no question matches"):
        select_questions(QUESTIONS, [2], "no")
