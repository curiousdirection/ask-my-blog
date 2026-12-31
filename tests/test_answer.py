import json
from dataclasses import asdict
from types import SimpleNamespace

import pytest
from botocore.exceptions import NoCredentialsError
from fakes import ARTICLES, CAREERS, GATSBY, article_agent

from pydantic_ai import ModelResponse, RequestUsage, TextPart
from pydantic_ai.exceptions import ModelAuthenticationError, ModelNotFoundError, UserError
from pydantic_ai.models import infer_model

from ask_my_blog.answer import (
    CLI_ERRORS,
    AnswerError,
    Usage,
    ask_article,
    build_article_agent,
    build_article_system,
    cost_usd,
    explain,
    find_article,
    format_answer,
    main,
)


def test_build_article_system_has_the_url_the_date_and_the_new_address():
    system = build_article_system(GATSBY)
    assert 'date="2018-07-28" url="https://learnitmyway.com/gatsby-vs-hugo/"' in system
    assert 'moved_to="https://medium.freecodecamp.org/gatsby-vs-hugo"' in system


def test_build_article_agent_uses_ergo_on_bedrock_by_default(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-north-1")
    model = infer_model(build_article_agent().model)
    assert model.model_name == "global.amazon.ergo-1.0"
    assert model.system == "bedrock"


def test_build_article_agent_caches_the_article_and_sets_effort():
    agent = build_article_agent(model="openai:gpt-6-luna", effort="low")
    assert agent.model_settings["cache"] == {"messages": False}
    assert agent.model_settings["thinking"] == "low"


def test_build_article_agent_leaves_effort_to_the_model_by_default():
    settings = build_article_agent().model_settings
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


def test_build_article_agent_stays_under_small_model_output_limits():
    assert build_article_agent().model_settings["max_tokens"] < 10_000
    assert build_article_agent(max_tokens=500).model_settings["max_tokens"] == 500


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
    assert cost_usd(article_agent("Thesis.").run_sync("Why?").all_messages()) is None


def test_format_answer_shows_the_cost():
    text = format_answer(ask_article(article_agent("Thesis."), CAREERS, "Why?"))
    assert text.startswith("Thesis.\n")
    assert "cost unknown" in text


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


def test_ask_article_sends_only_the_open_article_and_the_question():
    seen = []
    answer = ask_article(article_agent(" Because of my thesis. ", seen=seen), CAREERS, "Why?")
    messages, _ = seen[0]
    assert CAREERS.body in messages[0].instructions
    assert GATSBY.body not in messages[0].instructions
    assert "follow-up" not in messages[0].instructions
    assert messages[0].parts[-1].content == "Why?"
    assert answer.text == "Because of my thesis."
    assert answer.usage == Usage(input_tokens=20, output_tokens=100, cache_write_tokens=0, cache_read_tokens=25_000)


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


def test_chat_option_sends_the_earlier_answers_with_each_question(tmp_path, monkeypatch, capsys):
    (tmp_path / "articles.json").write_text(json.dumps({"articles": [asdict(CAREERS)]}), encoding="utf-8")
    seen = []
    agent = article_agent("The algorithm.", "It was fun.", seen=seen)
    typed = iter(["Why?", ""])
    monkeypatch.setattr("ask_my_blog.answer.build_article_agent", lambda *args: agent)
    monkeypatch.setattr("builtins.input", lambda prompt: next(typed))
    monkeypatch.setattr("sys.argv", [
        "ask", "--chat", "--article", CAREERS.url, "--articles", str(tmp_path / "articles.json"), "What did they like?",
    ])

    main()

    messages, _ = seen[1]
    assert [m.parts[0].content for m in messages] == ["What did they like?", "The algorithm.", "Why?"]
    printed = capsys.readouterr().out
    assert printed.index("The algorithm.") < printed.index("It was fun.")


def test_ask_article_raises_when_the_answer_is_cut_off():
    with pytest.raises(AnswerError, match="--max-tokens"):
        ask_article(article_agent("Because of", finish_reason="length"), CAREERS, "Why?")


def test_find_article_ignores_the_last_slash():
    assert find_article(ARTICLES, "https://learnitmyway.com/gatsby-vs-hugo") == GATSBY
    assert find_article(ARTICLES, "https://learnitmyway.com/other/") is None
