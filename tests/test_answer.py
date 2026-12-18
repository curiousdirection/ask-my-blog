import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ask_my_blog.answer import (
    AnswerError,
    Usage,
    answer_schema,
    ask,
    build_system,
    cost_usd,
    format_answer,
)
from ask_my_blog.articles import Article, load_articles
from ask_my_blog.evals import DEFAULT_QUESTIONS, report_markdown, run, sources_match

CAREERS = Article(
    title="Why I changed careers",
    date="2016-08-10",
    url="https://learnitmyway.com/2016/08/10/why-i-changed-careers/",
    excerpt="",
    external_url=None,
    body="I liked the algorithm in my thesis.\n",
)
GATSBY = Article(
    title="Gatsby vs Hugo, a detailed comparison",
    date="2018-07-28",
    url="https://learnitmyway.com/gatsby-vs-hugo/",
    excerpt="",
    external_url="https://medium.freecodecamp.org/gatsby-vs-hugo",
    body="This article has been moved to Medium.\n",
)
ARTICLES = [CAREERS, GATSBY]


class FakeClient:
    """Stands in for anthropic.Anthropic and records each request."""

    def __init__(self, data=None, stop_reason="end_turn", model="claude-haiku-5-5"):
        self.requests = []
        self.data = data or {"answer": " Because of my thesis. ", "sources": [CAREERS.url, CAREERS.url]}
        self.stop_reason = stop_reason
        self.model = model
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        return SimpleNamespace(
            model=self.model,
            stop_reason=self.stop_reason,
            stop_details=None,
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text=json.dumps(self.data)),
            ],
            usage=SimpleNamespace(
                input_tokens=20,
                output_tokens=100,
                cache_creation_input_tokens=None,
                cache_read_input_tokens=25_000,
            ),
        )


def test_build_system_has_every_article_with_url_and_date():
    system = build_system(ARTICLES)
    assert 'date="2016-08-10" url="https://learnitmyway.com/2016/08/10/why-i-changed-careers/"' in system
    assert "I liked the algorithm in my thesis." in system
    assert 'moved_to="https://medium.freecodecamp.org/gatsby-vs-hugo"' in system


def test_answer_schema_only_allows_known_urls():
    items = answer_schema(ARTICLES)["properties"]["sources"]["items"]
    assert items["enum"] == [CAREERS.url, GATSBY.url]


def test_ask_sends_cached_articles_and_question():
    client = FakeClient()
    ask(client, ARTICLES, "Why did you change careers?", effort="low")
    request = client.requests[0]
    assert request["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in request
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert request["output_config"]["effort"] == "low"
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["messages"] == [{"role": "user", "content": "Why did you change careers?"}]


def test_ask_maps_sources_to_articles_once():
    answer = ask(FakeClient(), ARTICLES, "Why?")
    assert answer.text == "Because of my thesis."
    assert answer.sources == [CAREERS]
    assert answer.usage == Usage(input_tokens=20, output_tokens=100, cache_write_tokens=0, cache_read_tokens=25_000)
    assert answer.cost_usd == pytest.approx((20 * 0.10 + 100 * 0.50 + 25_000 * 0.01) / 1_000_000)


def test_ask_asks_for_fallback_on_opus():
    client = FakeClient(model="claude-opus-5-5")
    ask(client, ARTICLES, "Why?", model="claude-opus-5-5")
    assert client.requests[0]["fallbacks"] == "default"
    assert client.requests[0]["betas"] == ["server-side-fallback-2026-07-01"]


def test_ask_raises_on_refusal():
    with pytest.raises(AnswerError, match="refused"):
        ask(FakeClient(stop_reason="refusal"), ARTICLES, "Why?")


def test_ask_raises_on_cut_off_answer():
    with pytest.raises(AnswerError, match="max_tokens"):
        ask(FakeClient(stop_reason="max_tokens"), ARTICLES, "Why?")


def test_cost_is_unknown_for_unknown_model():
    assert cost_usd("some-other-model", Usage(1, 1, 1, 1)) is None


def test_format_answer_shows_links_dates_and_cost():
    text = format_answer(ask(FakeClient(), ARTICLES, "Why?"))
    assert "- [Why I changed careers](https://learnitmyway.com/2016/08/10/why-i-changed-careers/) (2016-08-10)" in text
    assert "cost $0.0003" in text


def test_format_answer_says_when_there_are_no_sources():
    client = FakeClient(data={"answer": "The blog does not cover it.", "sources": []})
    assert "Sources: none" in format_answer(ask(client, ARTICLES, "Vector databases?"))


def test_sources_match():
    answer = ask(FakeClient(), ARTICLES, "Why?")
    assert sources_match(answer, [CAREERS.url])
    assert not sources_match(answer, [CAREERS.url, GATSBY.url])
    assert not sources_match(answer, [])


def test_run_and_report():
    questions = [
        {"id": 1, "question": "Why?", "expected_sources": [CAREERS.url], "good_answer": "The thesis", "tests": "x"},
        {"id": 2, "question": "RAG?", "expected_sources": [], "good_answer": "Not covered", "tests": "y"},
    ]
    rows = run(FakeClient(), ARTICLES, questions, "claude-haiku-5-5", "medium", progress=lambda _: None)
    assert [r["sources_match"] for r in rows] == [True, False]
    report = report_markdown(rows, "claude-haiku-5-5", "medium")
    assert "| 1 | Why? | yes |" in report
    assert "Sources match: 1/2." in report
    assert "A good answer: Not covered" in report


def test_starter_questions_are_well_formed():
    questions = json.loads(DEFAULT_QUESTIONS.read_text(encoding="utf-8"))
    assert [q["id"] for q in questions] == list(range(1, 11))
    assert all(q["question"] and q["good_answer"] for q in questions)


BLOG_CONTENT = os.environ.get("BLOG_CONTENT_DIR")


@pytest.mark.skipif(
    not BLOG_CONTENT and not os.environ.get("CI"),
    reason="BLOG_CONTENT_DIR is not set",
)
def test_starter_questions_point_at_real_articles():
    assert BLOG_CONTENT, "BLOG_CONTENT_DIR must be set in CI"
    urls = {a.url for a in load_articles(Path(BLOG_CONTENT))}
    questions = json.loads(DEFAULT_QUESTIONS.read_text(encoding="utf-8"))
    for q in questions:
        assert set(q["expected_sources"]) <= urls, q["id"]
