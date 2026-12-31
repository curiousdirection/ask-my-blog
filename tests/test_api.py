import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from botocore.exceptions import ConnectTimeoutError
from pydantic_ai import ModelResponse, TextPart, ThinkingPart
from pydantic_ai.models.function import FunctionModel

from ask_my_blog import api
from ask_my_blog.answer import build_article_agent
from ask_my_blog.articles import SITE_URL, Article
from ask_my_blog.limits import LimitReached

CAREERS = Article(
    title="Why I changed careers",
    date="2016-08-10",
    url="https://learnitmyway.com/careers/",
    excerpt="",
    external_url=None,
    body="I liked the algorithm in my thesis.\n",
)


@pytest.fixture(autouse=True)
def one_article(monkeypatch):
    monkeypatch.setattr(api, "articles", lambda: [CAREERS])


class FakeLimits:
    def __init__(self, error=None):
        self.error = error
        self.ips = []
        self.rating_ips = []

    def count_question(self, ip):
        self.ips.append(ip)
        if self.error:
            raise self.error

    def count_rating(self, ip):
        self.rating_ips.append(ip)
        if self.error:
            raise self.error


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    fake = FakeLimits()
    monkeypatch.setattr(api, "limits", lambda: fake)
    return fake


def model_answers(monkeypatch, text, finish_reason="stop"):
    agent = build_article_agent()
    agent.model = FunctionModel(
        lambda messages, info: ModelResponse(parts=[TextPart(text)], finish_reason=finish_reason),
        model_name="ergo",
    )
    monkeypatch.setattr(api, "article_agent", lambda: agent)


def post(body, origin=SITE_URL, method="POST", **event):
    result = api.handler(
        {
            "headers": {"origin": origin} if origin else {},
            "requestContext": {"http": {"method": method, "sourceIp": "203.0.113.7"}},
            "body": body if isinstance(body, str) else json.dumps(body),
            **event,
        },
        None,
    )
    return result["statusCode"], json.loads(result["body"])


def test_answers_a_question_about_an_article(monkeypatch):
    model_answers(monkeypatch, "Because of **their** thesis.")
    request = {"article": CAREERS.url, "question": "Why?"}
    encoded = base64.b64encode(json.dumps(request).encode()).decode()
    for status, answer in [post(request), post(encoded, isBase64Encoded=True)]:
        assert status == 200
        assert answer.pop("answer_id")
        assert answer == {"answer": "Because of **their** thesis.", "model": "ergo"}


def test_saves_the_question_and_the_answer_without_the_ip_address(monkeypatch, capsys):
    model_answers(monkeypatch, "Because of\n**their** thesis.")
    post({"article": CAREERS.url, "question": "Warum?"})
    log = capsys.readouterr().out
    saved = json.loads(log)
    assert saved["article"] == CAREERS.url
    assert saved["question"] == "Warum?"
    assert saved["answer"] == "Because of\n**their** thesis."
    assert "203.0.113.7" not in log


def test_answers_a_follow_up_question_and_logs_the_earlier_messages(monkeypatch, limits, capsys):
    seen = []

    def respond(messages, info):
        seen.extend(part.content for message in messages for part in message.parts)
        return ModelResponse(parts=[TextPart("It was fun.")])

    agent = build_article_agent()
    agent.model = FunctionModel(respond)
    monkeypatch.setattr(api, "article_agent", lambda: agent)
    earlier = [{"question": "What did they like?", "answer": "a" * 4000}] * 4

    status, answer = post({"article": CAREERS.url, "question": "Why?", "earlier": earlier})

    assert (status, answer["answer"]) == (200, "It was fun.")
    assert seen == ["What did they like?", "a" * 4000] * 4 + ["Why?"]
    saved = json.loads(capsys.readouterr().out)
    assert saved["question"] == "Why?"
    assert saved["earlier"] == earlier
    assert limits.ips == ["203.0.113.7"]


def test_saves_a_question_that_got_no_answer(monkeypatch, capsys):
    model_answers(monkeypatch, "Because of", finish_reason="length")
    post({"article": CAREERS.url, "question": "Why?"})
    assert json.loads(capsys.readouterr().out) == {
        "article": CAREERS.url,
        "question": "Why?",
        "error": "model_error",
    }


def test_saves_a_rating_with_the_id_of_its_answer(monkeypatch, limits, capsys):
    model_answers(monkeypatch, "Because of their thesis.")
    _, answer = post({"article": CAREERS.url, "question": "Why?"})
    assert post({"answer_id": answer["answer_id"], "rating": "down"}) == (200, {})
    question, rating = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert question["answer_id"] == answer["answer_id"]
    assert rating == {"answer_id": answer["answer_id"], "rating": "down"}
    assert limits.ips == limits.rating_ips == ["203.0.113.7"]


def test_does_not_save_a_rating_over_the_limit(limits, capsys):
    limits.error = LimitReached("visitor_limit")
    rating = {"answer_id": "9b2d5c1e-7a43-4f0e-8d16-3c5b2a9e7f40", "rating": "up"}
    assert post(rating) == (429, {"error": "visitor_limit"})
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("origin", [None, "https://example.com"])
def test_rejects_other_sites(origin):
    request = {"article": CAREERS.url, "question": "Why?"}
    assert post(request, origin=origin) == (403, {"error": "origin_not_allowed"})


def test_rejects_other_methods():
    assert post("", method="GET") == (405, {"error": "method_not_allowed"})


@pytest.mark.parametrize(
    "body",
    [
        "",
        "not json",
        {"article": CAREERS.url},
        {"article": CAREERS.url, "question": "  "},
        {"article": CAREERS.url, "question": "a" * 501},
        {"article": CAREERS.url, "question": "Why?", "earlier": [{"question": "What?", "answer": "This."}] * 5},
        {"article": CAREERS.url, "question": "Why?", "earlier": [{"question": "a" * 501, "answer": "This."}]},
        {"article": CAREERS.url, "question": "Why?", "earlier": [{"question": "What?", "answer": " "}]},
        {"article": CAREERS.url, "question": "Why?", "earlier": [{"question": "What?", "answer": "a" * 4001}]},
        {"answer_id": "9b2d5c1e-7a43-4f0e-8d16-3c5b2a9e7f40", "rating": "five stars"},
        {"answer_id": "any text", "rating": "up"},
    ],
)
def test_rejects_an_invalid_request(body):
    assert post(body) == (400, {"error": "invalid_request"})


def test_rejects_an_unknown_article():
    request = {"article": "https://learnitmyway.com/other/", "question": "Why?"}
    assert post(request) == (404, {"error": "article_not_found"})


@pytest.mark.parametrize(
    ("limit_error", "expected"),
    [
        (LimitReached("visitor_limit"), (429, {"error": "visitor_limit"})),
        (LimitReached("daily_limit"), (429, {"error": "daily_limit"})),
        (ConnectTimeoutError(endpoint_url="dynamodb"), (500, {"error": "counter_error"})),
    ],
)
def test_does_not_call_the_model_without_a_counted_question(monkeypatch, limits, limit_error, expected):
    monkeypatch.setattr(api, "article_agent", lambda: pytest.fail("called the model"))
    limits.error = limit_error
    assert post({"article": CAREERS.url, "question": "Why?"}) == expected
    assert limits.ips == ["203.0.113.7"]


def test_does_not_count_a_rejected_request(limits):
    post({"article": "https://learnitmyway.com/other/", "question": "Why?"})
    assert limits.ips == []


def test_an_answer_that_is_cut_off_is_a_model_error(monkeypatch):
    model_answers(monkeypatch, "Because of", finish_reason="length")
    assert post({"article": CAREERS.url, "question": "Why?"}) == (502, {"error": "model_error"})


def test_an_empty_answer_is_a_model_error_after_one_call(monkeypatch):
    calls = []

    def respond(messages, info):
        calls.append(messages)
        return ModelResponse(parts=[])

    agent = build_article_agent()
    agent.model = FunctionModel(respond)
    monkeypatch.setattr(api, "article_agent", lambda: agent)
    assert post({"article": CAREERS.url, "question": "Why?"}) == (502, {"error": "model_error"})
    assert len(calls) == 1


def test_the_log_does_not_contain_what_the_model_wrote(monkeypatch, caplog):
    agent = build_article_agent()
    agent.model = FunctionModel(
        lambda messages, info: ModelResponse(
            parts=[ThinkingPart("The reader asks about their secret.")], finish_reason="content_filter"
        )
    )
    monkeypatch.setattr(api, "article_agent", lambda: agent)
    assert post({"article": CAREERS.url, "question": "Why?"}) == (502, {"error": "model_error"})
    assert "ContentFilterError" in caplog.text
    assert "secret" not in caplog.text


@pytest.mark.parametrize(
    ("aws_status", "aws_code", "expected"),
    [
        (429, "ThrottlingException", (429, {"error": "too_many_requests"})),
        (400, "ServiceQuotaExceededException", (429, {"error": "too_many_requests"})),
        (503, "ServiceUnavailableException", (502, {"error": "model_error"})),
        (403, "AccessDeniedException", (502, {"error": "model_error"})),
    ],
)
def test_passes_on_an_aws_error_after_one_call(monkeypatch, capsys, aws_status, aws_code, expected):
    calls = []

    class FakeBedrock(BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append(self.path)
            self.rfile.read(int(self.headers["Content-Length"]))
            content = json.dumps({"message": "No."}).encode()
            self.send_response(aws_status)
            self.send_header("x-amzn-ErrorType", aws_code)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), FakeBedrock)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("AWS_ENDPOINT_URL_BEDROCK_RUNTIME", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-north-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    api.article_agent.cache_clear()
    try:
        assert post({"article": CAREERS.url, "question": "Why?"}) == expected
    finally:
        api.article_agent.cache_clear()
        server.shutdown()
        server.server_close()
    assert len(calls) == 1
    assert json.loads(capsys.readouterr().out)["error"] == expected[1]["error"]
