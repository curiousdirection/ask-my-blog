import json
import threading
from contextlib import asynccontextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from botocore.exceptions import ConnectTimeoutError
from pydantic_ai.exceptions import ModelRateLimitError
from pydantic_ai.models.function import DeltaThinkingPart, FunctionModel
from starlette.testclient import TestClient

from ask_my_blog import backend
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
    monkeypatch.setattr(backend, "articles", lambda: [CAREERS])


class FakeLimits:
    def __init__(self, error=None):
        self.error = error
        self.ips = []

    def count_question(self, ip):
        self.ips.append(ip)
        if self.error:
            raise self.error


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    fake = FakeLimits()
    monkeypatch.setattr(backend, "limits", lambda: fake)
    return fake


class FakeModel(FunctionModel):
    def __init__(self, parts, finish_reason):
        async def stream(messages, info):
            for part in parts:
                if isinstance(part, Exception):
                    raise part
                yield part

        super().__init__(stream_function=stream, model_name="ergo")
        self.reason = finish_reason

    @asynccontextmanager
    async def request_stream(self, *args, **kwargs):
        async with super().request_stream(*args, **kwargs) as response:
            response.finish_reason = self.reason
            yield response


def model_answers(monkeypatch, *parts, finish_reason="stop"):
    agent = build_article_agent()
    agent.model = FakeModel(parts, finish_reason)
    monkeypatch.setattr(backend, "article_agent", lambda: agent)


def post(body, origin=SITE_URL):
    """The status code, and the JSON of each line."""
    response = TestClient(backend.app).post(
        "/",
        content=body if isinstance(body, str) else json.dumps(body),
        headers={
            "x-amzn-request-context": json.dumps({"http": {"sourceIp": "203.0.113.7"}}),
            **({"origin": origin} if origin else {}),
        },
    )
    return response.status_code, *[json.loads(line) for line in response.text.splitlines()]


def test_answers_a_question_about_an_article(monkeypatch):
    model_answers(monkeypatch, "Because of ", "**their** thesis.")
    assert post({"article": CAREERS.url, "question": "Why?"}) == (
        200,
        {"text": "Because of "},
        {"text": "**their** thesis."},
        {"model": "ergo"},
    )


@pytest.mark.parametrize("origin", [None, "https://example.com"])
def test_rejects_other_sites(origin):
    request = {"article": CAREERS.url, "question": "Why?"}
    assert post(request, origin=origin) == (403, {"error": "origin_not_allowed"})


@pytest.mark.parametrize(
    "body",
    [
        "",
        "not json",
        {"article": CAREERS.url},
        {"article": CAREERS.url, "question": "  "},
        {"article": CAREERS.url, "question": "a" * 501},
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
    monkeypatch.setattr(backend, "article_agent", lambda: pytest.fail("called the model"))
    limits.error = limit_error
    assert post({"article": CAREERS.url, "question": "Why?"}) == expected
    assert limits.ips == ["203.0.113.7"]


def test_does_not_count_a_rejected_request(limits):
    post({"article": "https://learnitmyway.com/other/", "question": "Why?"})
    assert limits.ips == []


@pytest.mark.parametrize(
    ("parts", "finish_reason", "code"),
    [
        (["Because of"], "length", "model_error"),
        (["Because of", ModelRateLimitError(429, "ergo")], "stop", "too_many_requests"),
    ],
)
def test_an_answer_that_stops_early_ends_with_an_error(monkeypatch, parts, finish_reason, code):
    model_answers(monkeypatch, *parts, finish_reason=finish_reason)
    assert post({"article": CAREERS.url, "question": "Why?"}) == (200, {"text": "Because of"}, {"error": code})


def test_the_log_does_not_contain_what_the_model_wrote(monkeypatch, caplog):
    thinking = {0: DeltaThinkingPart(content="The reader asks about their secret.")}
    model_answers(monkeypatch, thinking, finish_reason="content_filter")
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
def test_passes_on_an_aws_error_after_one_call(monkeypatch, aws_status, aws_code, expected):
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
    backend.article_agent.cache_clear()
    try:
        assert post({"article": CAREERS.url, "question": "Why?"}) == expected
    finally:
        backend.article_agent.cache_clear()
        server.shutdown()
        server.server_close()
    assert len(calls) == 1
