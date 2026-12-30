from textwrap import dedent
from types import SimpleNamespace

import pytest
from botocore.exceptions import NoCredentialsError
from fakes import ARTICLES, CAREERS, GATSBY, article_agent, careers_agent, fake_agent, knowledge_base_agent

from pydantic_ai import ModelResponse, RequestUsage, TextPart
from pydantic_ai.exceptions import ModelAuthenticationError, ModelNotFoundError, UserError
from pydantic_ai.models import infer_model

from ask_my_blog.answer import (
    CLI_ERRORS,
    AnswerError,
    Usage,
    answer_type,
    ask,
    ask_article,
    build_agent,
    build_article_agent,
    build_system,
    cost_usd,
    explain,
    find_article,
    format_answer,
)
from ask_my_blog.articles import Article
from ask_my_blog.search.knowledge_base import KnowledgeBase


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


def test_ask_article_sends_only_the_open_article_and_the_question():
    seen = []
    answer = ask_article(article_agent(" Because of my thesis. ", seen=seen), CAREERS, "Why?")
    messages, _ = seen[0]
    assert CAREERS.body in messages[0].instructions
    assert GATSBY.body not in messages[0].instructions
    assert "follow-up" not in messages[0].instructions
    assert messages[0].parts[-1].content == "Why?"
    assert answer.text == "Because of my thesis."
    assert "Sources" not in format_answer(answer)


def test_ask_article_sends_the_earlier_messages_before_the_question(monkeypatch):
    seen = []
    agent = article_agent("They liked it.", seen=seen)
    monkeypatch.setattr(ModelResponse, "cost", lambda self: SimpleNamespace(total_price=0.01))

    answer = ask_article(agent, CAREERS, "Why?", [("What did they study?", "Algorithms."), ("When?", "In 2016.")])

    messages, info = seen[0]
    assert [(type(m).__name__, m.parts[0].content) for m in messages] == [
        ("ModelRequest", "What did they study?"),
        ("ModelResponse", "Algorithms."),
        ("ModelRequest", "When?"),
        ("ModelResponse", "In 2016."),
        ("ModelRequest", "Why?"),
    ]
    assert CAREERS.body in info.instructions
    assert "follow-up question" in info.instructions
    assert answer.question == "Why?"
    assert answer.cost_usd == 0.01


def test_ask_article_raises_when_the_answer_is_cut_off():
    with pytest.raises(AnswerError, match="--max-tokens"):
        ask_article(article_agent("Because of", finish_reason="length"), CAREERS, "Why?")


def test_find_article_ignores_the_last_slash():
    assert find_article(ARTICLES, "https://learnitmyway.com/gatsby-vs-hugo") == GATSBY
    assert find_article(ARTICLES, "https://learnitmyway.com/other/") is None
