import json
import os
import subprocess
from pathlib import Path

import pytest
from fakes import ARTICLES, CAREERS, GATSBY, article_agent, careers_agent, fake_agent, knowledge_base_agent

from ask_my_blog.answer import DEFAULT_TOP, ask
from ask_my_blog.articles import load_articles
from ask_my_blog.evals.run_questions import (
    ARTICLE_QUESTIONS,
    DEFAULT_QUESTIONS,
    git_version,
    report_markdown,
    run,
    select_questions,
    sources_match,
)
from ask_my_blog.search.knowledge_base import KnowledgeBase, chunk_article


def test_sources_match():
    answer = ask(careers_agent(), ARTICLES, "Why?")
    assert sources_match(answer, [CAREERS.url])
    assert not sources_match(answer, [CAREERS.url, GATSBY.url])
    assert not sources_match(answer, [])


def test_run_and_report():
    questions = [
        {"id": 1, "question": "Why?", "expected_sources": [CAREERS.url], "good_answer": "The thesis", "tests": "x"},
        {"id": 2, "question": "RAG?", "expected_sources": [], "good_answer": "Not covered", "tests": "y"},
    ]
    agent = fake_agent({"answer": "Thesis.", "sources": [CAREERS.url]}, {"answer": "RAG.", "sources": [CAREERS.url]})
    rows = run(agent, ARTICLES, questions, progress=lambda _: None)
    assert [r["sources_match"] for r in rows] == [True, False]
    report = report_markdown(rows, "openai:gpt-6-luna", None)
    assert "| 1 | Why? | yes |" in report
    assert "Sources match: 1/2." in report
    assert "A good answer: Not covered" in report


def test_run_and_report_search_found():
    questions = [
        {"id": 1, "question": "Gatsby?", "expected_sources": [GATSBY.url], "good_answer": "a"},
        {"id": 2, "question": "thesis", "expected_sources": [GATSBY.url], "good_answer": "b"},
        {"id": 3, "question": "Kubernetes?", "expected_sources": [], "good_answer": "c"},
    ]
    agent = knowledge_base_agent(
        {"answer": "No source.", "sources": []}, {"answer": "Thesis.", "sources": [CAREERS.url]}, seen=[]
    )
    progress = []
    rows = run(agent, ARTICLES, questions, progress=progress.append, knowledge_base=KnowledgeBase(ARTICLES))
    assert [r["search_found"] for r in rows] == [True, False, None]
    assert [r["sources_match"] for r in rows] == [False, False, True]
    assert "search found: n/a" in progress[2]
    report = report_markdown(rows, "openai:gpt-6-luna", None, "knowledge-base", 8)
    assert report.startswith("# Knowledge-base run: openai:gpt-6-luna, effort default, top 8\n")
    assert "| 1 | Gatsby? | yes | no |" in report
    assert "| 3 | Kubernetes? | n/a | yes |" in report
    assert "Search found all expected articles: 1/2." in report
    assert "Sources match: 1/3." in report


def test_one_prompt_report_has_no_search_column():
    rows = run(careers_agent(), ARTICLES, [
        {"id": 1, "question": "Why?", "expected_sources": [CAREERS.url], "good_answer": "a"}
    ], progress=lambda _: None)
    assert rows[0]["search_found"] is None
    report = report_markdown(rows, "m", None)
    assert report.startswith("# One-prompt run: m")
    assert "Search found" not in report


def test_run_and_report_one_article():
    questions = [
        {"id": 1, "article": CAREERS.url, "question": "Why?", "good_answer": "a", "held_out": False},
        {"id": 2, "article": GATSBY.url, "question": "Speed?", "good_answer": "b", "held_out": True},
    ]
    seen = []
    rows = run(article_agent("Thesis.", "Not covered.", seen=seen), ARTICLES, questions, progress=lambda _: None)
    assert [CAREERS.body in messages[0].instructions for messages, _ in seen] == [True, False]
    report = report_markdown(rows, "m", None, "one-article")
    assert report.startswith("# One-article run: m")
    assert "| 1 | Why? | no |" in report
    assert "## 2. Speed? (held out)" in report
    assert f"Article: {GATSBY.url}" in report
    assert "Sources match" not in report


def test_report_shows_the_note_and_the_commit():
    row = {"id": 1, "question": "Why?", "good_answer": "a", "formatted": "b", "cost_usd": None,
           "seconds": 1.0, "sources_match": True}
    report = report_markdown([row], "m", None, commit="abc123", note="send 12 chunks")
    assert "Note: send 12 chunks" in report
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


def test_starter_questions_are_well_formed():
    questions = json.loads(DEFAULT_QUESTIONS.read_text(encoding="utf-8"))
    assert [q["id"] for q in questions] == list(range(1, 13))
    assert all(q["question"] and q["good_answer"] for q in questions)


def test_article_questions_are_well_formed():
    questions = json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8"))
    assert [q["id"] for q in questions] == list(range(1, 31))
    assert all(q["question"] and q["good_answer"] for q in questions)
    assert sum(q["held_out"] for q in questions) == 10


BLOG_CONTENT = os.environ.get("BLOG_CONTENT_DIR")

# Starter questions for which the search does not find every expected article.
# When the search improves, remove the questions that it now finds.
KNOWN_SEARCH_MISSES = {2, 4, 5, 7, 8, 9}


@pytest.mark.skipif(
    not BLOG_CONTENT and not os.environ.get("CI"),
    reason="BLOG_CONTENT_DIR is not set",
)
def test_starter_questions_point_at_real_sections():
    assert BLOG_CONTENT, "BLOG_CONTENT_DIR must be set in CI"
    articles = load_articles(Path(BLOG_CONTENT))
    urls = {a.url for a in articles}
    sections = {(c.article.url, c.heading_path) for a in articles for c in chunk_article(a)}
    questions = json.loads(DEFAULT_QUESTIONS.read_text(encoding="utf-8"))
    for q in questions:
        assert set(q["expected_sources"]) <= urls, q["id"]
        assert {(s["url"], s["section"]) for s in q["expected_sections"]} <= sections, q["id"]
        assert {s["url"] for s in q["expected_sections"]} == set(q["expected_sources"]), q["id"]


@pytest.mark.skipif(
    not BLOG_CONTENT and not os.environ.get("CI"),
    reason="BLOG_CONTENT_DIR is not set",
)
def test_article_questions_point_at_real_sections():
    assert BLOG_CONTENT, "BLOG_CONTENT_DIR must be set in CI"
    articles = load_articles(Path(BLOG_CONTENT))
    sections = {a.url: {c.heading_path for c in chunk_article(a)} for a in articles}
    for q in json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8")):
        assert set(q["sections"]) <= sections[q["article"]], q["id"]


@pytest.mark.skipif(
    not BLOG_CONTENT and not os.environ.get("CI"),
    reason="BLOG_CONTENT_DIR is not set",
)
def test_search_misses_only_the_known_starter_questions():
    assert BLOG_CONTENT, "BLOG_CONTENT_DIR must be set in CI"
    knowledge_base = KnowledgeBase(load_articles(Path(BLOG_CONTENT)))
    questions = json.loads(DEFAULT_QUESTIONS.read_text(encoding="utf-8"))
    missed = set()
    for q in questions:
        found = {p.article.url for p in knowledge_base.search(q["question"], DEFAULT_TOP)}
        if not set(q["expected_sources"]) <= found:
            missed.add(q["id"])
    assert missed == KNOWN_SEARCH_MISSES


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
