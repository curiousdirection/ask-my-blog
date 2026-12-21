import json
import os
from pathlib import Path

import pytest

from pydantic_ai import ModelResponse, RequestUsage, TextPart, ToolCallPart
from pydantic_ai.exceptions import ModelAuthenticationError, ModelNotFoundError
from pydantic_ai.models import infer_model
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ask_my_blog.answer import (
    AnswerError,
    Usage,
    answer_type,
    ask,
    build_agent,
    build_system,
    cost_usd,
    explain,
    format_answer,
)
from ask_my_blog.articles import Article, load_articles
from ask_my_blog.evals import DEFAULT_QUESTIONS, report_markdown, run, sources_match
from ask_my_blog.search import SearchIndex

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
USAGE = RequestUsage(input_tokens=20, output_tokens=100, cache_read_tokens=25_000)


def fake_agent(*answers, seen=None, mode="search"):
    """An agent whose model returns each answer in turn, as a call to the output tool."""
    queue = list(answers)

    def respond(messages, info: AgentInfo):
        if seen is not None:
            seen.append((messages, info))
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, queue.pop(0))],
            usage=USAGE,
        )

    agent = build_agent(ARTICLES, mode=mode)
    agent.model = FunctionModel(respond)
    return agent


def careers_agent(**kwargs):
    kwargs.setdefault("mode", "all")
    return fake_agent({"answer": " Because of my thesis. ", "sources": [CAREERS.url, CAREERS.url]}, **kwargs)


def test_build_system_has_every_article_with_url_and_date():
    system = build_system(ARTICLES)
    assert 'date="2016-08-10" url="https://learnitmyway.com/2016/08/10/why-i-changed-careers/"' in system
    assert "I liked the algorithm in my thesis." in system
    assert 'moved_to="https://medium.freecodecamp.org/gatsby-vs-hugo"' in system


def test_answer_type_only_allows_known_urls():
    items = answer_type(ARTICLES).model_json_schema()["properties"]["sources"]["items"]
    assert items["enum"] == [CAREERS.url, GATSBY.url]


def test_build_agent_uses_openai_by_default(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    model = infer_model(build_agent(ARTICLES).model)
    assert model.model_name == "gpt-6-luna"
    assert model.system == "openai"


def test_build_agent_caches_articles_and_sets_effort():
    agent = build_agent(ARTICLES, effort="low")
    assert agent.model_settings["cache"] == {"messages": False}
    assert agent.model_settings["thinking"] == "low"


def test_build_agent_leaves_effort_to_the_model_by_default():
    assert "thinking" not in build_agent(ARTICLES).model_settings


def test_build_agent_stays_under_small_model_output_limits():
    assert build_agent(ARTICLES).model_settings["max_tokens"] < 10_000
    assert build_agent(ARTICLES, max_tokens=500).model_settings["max_tokens"] == 500


def test_ask_in_all_mode_sends_articles_as_instructions_and_the_question():
    seen = []
    ask(careers_agent(seen=seen), ARTICLES, "Why did you change careers?")
    messages, _ = seen[0]
    assert "I liked the algorithm in my thesis." in messages[0].instructions
    assert messages[0].parts[-1].content == "Why did you change careers?"


def test_ask_maps_sources_to_articles_once():
    answer = ask(careers_agent(), ARTICLES, "Why?")
    assert answer.text == "Because of my thesis."
    assert answer.sources == [CAREERS]
    assert answer.usage == Usage(input_tokens=20, output_tokens=100, cache_write_tokens=0, cache_read_tokens=25_000)


def test_ask_retries_when_the_model_cites_an_unknown_url():
    agent = fake_agent(
        {"answer": "Made up.", "sources": ["https://example.com/"]},
        {"answer": "Fixed.", "sources": [GATSBY.url]},
    )
    answer = ask(agent, ARTICLES, "Gatsby?")
    assert answer.sources == [GATSBY]


def test_ask_raises_when_the_model_never_gives_a_valid_answer():
    bad = {"answer": "Made up.", "sources": ["https://example.com/"]}
    with pytest.raises(AnswerError, match="no usable answer"):
        ask(fake_agent(*[bad] * 5), ARTICLES, "Gatsby?")


def test_cost_adds_up_known_models():
    def response(model_name):
        return ModelResponse(
            parts=[TextPart("x")],
            usage=RequestUsage(input_tokens=10_000, output_tokens=1_000),
            model_name=model_name,
            provider_name="openai",
        )

    one = cost_usd([response("gpt-6-luna")])
    assert one == pytest.approx((10_000 * 0.10 + 1_000 * 0.50) / 1_000_000)
    assert cost_usd([response("gpt-6-luna")] * 2) == pytest.approx(2 * one)


def test_cost_is_unknown_for_unknown_model():
    assert cost_usd(careers_agent().run_sync("Why?").all_messages()) is None


def test_format_answer_shows_links_dates_and_cost():
    text = format_answer(ask(careers_agent(), ARTICLES, "Why?"))
    assert "- [Why I changed careers](https://learnitmyway.com/2016/08/10/why-i-changed-careers/) (2016-08-10)" in text
    assert "cost unknown" in text


def test_format_answer_says_when_there_are_no_sources():
    agent = fake_agent({"answer": "The blog does not cover it.", "sources": []})
    assert "Sources: none" in format_answer(ask(agent, ARTICLES, "Vector databases?"))


def test_explain_auth_error_names_the_api_key_and_the_provider_message():
    error = ModelAuthenticationError(
        "m", "Invalid key", body={"message": "Incorrect API key provided.", "code": "invalid_api_key"}
    )
    text = explain(error, "openai:gpt-6-luna")
    assert "OPENAI_API_KEY" in text
    assert "invalid_api_key: Incorrect API key provided." in text


def test_explain_missing_model_names_the_model():
    error = ModelNotFoundError("m", "Not found")
    assert "openai:x was not found" in explain(error, "openai:x")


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
    agent = fake_agent({"answer": "Thesis.", "sources": [CAREERS.url]}, {"answer": "RAG.", "sources": [CAREERS.url]}, mode="all")
    rows = run(agent, ARTICLES, questions, progress=lambda _: None)
    assert [r["sources_match"] for r in rows] == [True, False]
    report = report_markdown(rows, "openai:gpt-6-luna", None, "all")
    assert report.startswith("# One-prompt run:")
    assert "| 1 | Why? | yes |" in report
    assert "Sources match: 1/2." in report
    assert "A good answer: Not covered" in report


def test_run_and_report_in_search_mode():
    questions = [
        {"id": 1, "question": "Why the thesis?", "expected_sources": [CAREERS.url], "good_answer": "x", "tests": "x"},
        {"id": 2, "question": "Gatsby or Hugo?", "expected_sources": [CAREERS.url], "good_answer": "y", "tests": "y"},
    ]
    agent = fake_agent({"answer": "Thesis.", "sources": [CAREERS.url]}, {"answer": "Moved.", "sources": [CAREERS.url]})
    rows = run(agent, ARTICLES, questions, SearchIndex(ARTICLES), progress=lambda _: None)
    assert [r["search_found"] for r in rows] == [True, False]
    assert rows[1]["retrieved"] == [GATSBY.url]
    report = report_markdown(rows, "openai:gpt-6-luna", None, "search")
    assert report.startswith("# Search run:")
    assert "| 2 | Gatsby or Hugo? | no | yes |" in report
    assert "Search found: 1/2. Sources match: 2/2." in report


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
