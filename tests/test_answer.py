import json
import os
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest
from botocore.exceptions import NoCredentialsError

from pydantic_ai import ModelResponse, RequestUsage, TextPart, ToolCallPart
from pydantic_ai.exceptions import ModelAuthenticationError, ModelNotFoundError, UserError
from pydantic_ai.models import infer_model
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ask_my_blog.answer import (
    CLI_ERRORS,
    DEFAULT_TOP,
    AnswerError,
    Usage,
    answer_type,
    ask,
    ask_article,
    build_agent,
    build_article_agent,
    build_knowledge_base_agent,
    build_system,
    cost_usd,
    explain,
    find_article,
    format_answer,
)
from ask_my_blog.articles import Article, load_articles
from ask_my_blog.evals import ARTICLE_QUESTIONS, DEFAULT_QUESTIONS, git_version, report_markdown, run, select_questions, sources_match
from ask_my_blog.knowledge_base import KnowledgeBase, chunk_article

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


def fake_agent(*answers, seen=None):
    """An agent whose model returns each answer in turn, as a call to the output tool."""
    queue = list(answers)

    def respond(messages, info: AgentInfo):
        if seen is not None:
            seen.append((messages, info))
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, queue.pop(0))],
            usage=USAGE,
        )

    agent = build_agent(ARTICLES)
    agent.model = FunctionModel(respond)
    return agent


def careers_agent(**kwargs):
    return fake_agent({"answer": " Because of my thesis. ", "sources": [CAREERS.url, CAREERS.url]}, **kwargs)


def test_build_system_has_every_article_with_url_and_date():
    system = build_system(ARTICLES)
    assert 'date="2016-08-10" url="https://learnitmyway.com/2016/08/10/why-i-changed-careers/"' in system
    assert "I liked the algorithm in my thesis." in system
    assert 'moved_to="https://medium.freecodecamp.org/gatsby-vs-hugo"' in system


def test_answer_type_only_allows_known_urls():
    items = answer_type(ARTICLES).model_json_schema()["properties"]["sources"]["items"]
    assert items["enum"] == [CAREERS.url, GATSBY.url]


def test_build_agent_uses_ergo_on_bedrock_by_default(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-north-1")
    model = infer_model(build_agent(ARTICLES).model)
    assert model.model_name == "global.amazon.ergo-1.0"
    assert model.system == "bedrock"


def test_build_agent_caches_articles_and_sets_effort():
    agent = build_agent(ARTICLES, model="openai:gpt-6-luna", effort="low")
    assert agent.model_settings["cache"] == {"messages": False}
    assert agent.model_settings["thinking"] == "low"


def test_build_agent_leaves_effort_to_the_model_by_default():
    settings = build_agent(ARTICLES).model_settings
    assert "thinking" not in settings
    assert "bedrock_additional_model_requests_fields" not in settings


def test_effort_reaches_the_bedrock_request_for_nova_2_lite(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-north-1")
    name = "bedrock:global.amazon.nova-2-lite-v1:0"
    model = infer_model(name)
    requests = []

    def converse(**request):
        requests.append(request)
        return {
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [
                        {"reasoningContent": {"reasoningText": {"text": "[REDACTED]"}}},
                        {"text": "It is about careers."},
                    ],
                }
            },
            "stopReason": "end_turn",
            "usage": {"inputTokens": 20, "outputTokens": 100, "totalTokens": 120},
            "ResponseMetadata": {"RequestId": "1", "HTTPStatusCode": 200, "HTTPHeaders": {}, "RetryAttempts": 0},
        }

    monkeypatch.setattr(model.client, "converse", converse)
    agent = build_article_agent(name, effort="low")
    with agent.override(model=model):
        answer = ask_article(agent, CAREERS, "what is this about?")

    assert requests[0]["additionalModelRequestFields"] == {
        "reasoningConfig": {"type": "enabled", "maxReasoningEffort": "low"}
    }
    assert answer.text == "It is about careers."


def test_nova_2_lite_rejects_an_effort_that_it_cannot_use():
    with pytest.raises(UserError, match="low or medium"):
        build_article_agent("bedrock:global.amazon.nova-2-lite-v1:0", effort="high")


def test_build_agent_stays_under_small_model_output_limits():
    assert build_agent(ARTICLES).model_settings["max_tokens"] < 10_000
    assert build_agent(ARTICLES, max_tokens=500).model_settings["max_tokens"] == 500


def test_ask_sends_articles_as_instructions_and_the_question():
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


def test_explain_bedrock_auth_error_names_aws_and_the_provider_message():
    error = ModelAuthenticationError(
        "m", "Denied", body={"Error": {"Code": "AccessDeniedException", "Message": "No access to the model."}}
    )
    text = explain(error, "bedrock:global.anthropic.claude-haiku-5-5")
    assert "AWS_PROFILE" in text
    assert "OPENAI_API_KEY" not in text
    assert "AccessDeniedException: No access to the model." in text


def test_missing_aws_credentials_are_a_short_message():
    error = NoCredentialsError()
    assert isinstance(error, CLI_ERRORS)
    assert "aws login" in explain(error, "bedrock:global.anthropic.claude-haiku-5-5")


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
    agent = fake_agent({"answer": "Thesis.", "sources": [CAREERS.url]}, {"answer": "RAG.", "sources": [CAREERS.url]})
    rows = run(agent, ARTICLES, questions, progress=lambda _: None)
    assert [r["sources_match"] for r in rows] == [True, False]
    report = report_markdown(rows, "openai:gpt-6-luna", None)
    assert "| 1 | Why? | yes |" in report
    assert "Sources match: 1/2." in report
    assert "A good answer: Not covered" in report


def knowledge_base_agent(*answers, seen):
    """Like fake_agent, for the knowledge-base version."""
    queue = list(answers)

    def respond(messages, info: AgentInfo):
        seen.append((messages, info))
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, queue.pop(0))], usage=USAGE)

    agent = build_knowledge_base_agent()
    agent.model = FunctionModel(respond)
    return agent


def test_knowledge_base_sends_only_the_chunks_that_the_search_found():
    seen = []
    agent = knowledge_base_agent({"answer": "Moved.", "sources": [GATSBY.url]}, seen=seen)

    answer = ask(agent, ARTICLES, "Gatsby?", KnowledgeBase(ARTICLES))

    messages, _ = seen[0]
    assert GATSBY.body in messages[0].instructions
    assert CAREERS.body not in messages[0].instructions
    assert answer.searched == [GATSBY]


def test_knowledge_base_retries_when_the_model_cites_an_article_that_the_search_did_not_find():
    seen = []
    agent = knowledge_base_agent(
        {"answer": "Made up.", "sources": [CAREERS.url]},  # a real article, but the model did not get it
        {"answer": "Moved.", "sources": [GATSBY.url]},
        seen=seen,
    )

    answer = ask(agent, ARTICLES, "Gatsby?", KnowledgeBase(ARTICLES))

    assert len(seen) == 2
    assert answer.sources == [GATSBY]


def test_knowledge_base_sends_the_heading_path_and_top_chunks():
    article = Article(
        title="Shortener",
        date="2020-01-01",
        url="https://learnitmyway.com/url-shortener/",
        excerpt="",
        external_url=None,
        body=dedent("""\
            ## Decisions

            ### No Redis cache

            The CDN is enough.

            ## Cost

            A cache costs money.
            """),
    )
    seen = []
    agent = knowledge_base_agent({"answer": "CDN.", "sources": [article.url]}, seen=seen)

    ask(agent, [article], "Redis cache?", KnowledgeBase([article]), top=1)

    messages, _ = seen[0]
    assert 'section="Decisions > No Redis cache">\n### No Redis cache' in messages[0].instructions
    assert "A cache costs money." not in messages[0].instructions


def test_knowledge_base_without_hits_makes_no_model_call():
    seen = []
    answer = ask(knowledge_base_agent(seen=seen), ARTICLES, "Kubernetes???", KnowledgeBase(ARTICLES))
    assert seen == []
    assert "does not cover" in answer.text
    assert answer.sources == answer.searched == []
    assert answer.usage == Usage(0, 0, 0, 0)
    assert answer.cost_usd == 0.0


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


def article_agent(*answers, seen=None, finish_reason="stop"):
    """Like fake_agent, for the one-article version: the model answers in plain text."""
    queue = list(answers)

    def respond(messages, info: AgentInfo):
        if seen is not None:
            seen.append((messages, info))
        return ModelResponse(parts=[TextPart(queue.pop(0))], usage=USAGE, finish_reason=finish_reason)

    agent = build_article_agent()
    agent.model = FunctionModel(respond)
    return agent


def test_ask_article_sends_only_the_open_article_and_the_question():
    seen = []
    answer = ask_article(article_agent(" Because of my thesis. ", seen=seen), CAREERS, "Why?")
    messages, _ = seen[0]
    assert CAREERS.body in messages[0].instructions
    assert GATSBY.body not in messages[0].instructions
    assert messages[0].parts[-1].content == "Why?"
    assert answer.text == "Because of my thesis."
    assert "Sources" not in format_answer(answer)


def test_ask_article_raises_when_the_answer_is_cut_off():
    with pytest.raises(AnswerError, match="--max-tokens"):
        ask_article(article_agent("Because of", finish_reason="length"), CAREERS, "Why?")


def test_find_article_ignores_the_last_slash():
    assert find_article(ARTICLES, "https://learnitmyway.com/gatsby-vs-hugo") == GATSBY
    assert find_article(ARTICLES, "https://learnitmyway.com/other/") is None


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
