import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from pydantic_ai import ModelResponse, TextPart, ThinkingPart
from pydantic_ai.models.function import FunctionModel

from ask_my_blog import backend
from ask_my_blog.answer import build_article_agent
from ask_my_blog.articles import SITE_URL, Article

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


def model_answers(monkeypatch, text, finish_reason="stop"):
    agent = build_article_agent()
    agent.model = FunctionModel(
        lambda messages, info: ModelResponse(parts=[TextPart(text)], finish_reason=finish_reason),
        model_name="ergo",
    )
    monkeypatch.setattr(backend, "article_agent", lambda: agent)


def post(body, origin=SITE_URL, method="POST", **event):
    result = backend.handler(
        {
            "headers": {"origin": origin} if origin else {},
            "requestContext": {"http": {"method": method}},
            "body": body if isinstance(body, str) else json.dumps(body),
            **event,
        },
        None,
    )
    return result["statusCode"], json.loads(result["body"])


def test_answers_a_question_about_an_article(monkeypatch):
    model_answers(monkeypatch, "Because of **their** thesis.")
    request = {"article": CAREERS.url, "question": "Why?"}
    expected = (200, {"answer": "Because of **their** thesis.", "model": "ergo"})
    assert post(request) == expected
    assert post(base64.b64encode(json.dumps(request).encode()).decode(), isBase64Encoded=True) == expected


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
    ],
)
def test_rejects_an_invalid_request(body):
    assert post(body) == (400, {"error": "invalid_request"})


def test_rejects_an_unknown_article():
    request = {"article": "https://learnitmyway.com/other/", "question": "Why?"}
    assert post(request) == (404, {"error": "article_not_found"})


def test_an_answer_that_is_cut_off_is_a_model_error(monkeypatch):
    model_answers(monkeypatch, "Because of", finish_reason="length")
    assert post({"article": CAREERS.url, "question": "Why?"}) == (502, {"error": "model_error"})


def test_the_log_does_not_contain_what_the_model_wrote(monkeypatch, caplog):
    agent = build_article_agent()
    agent.model = FunctionModel(
        lambda messages, info: ModelResponse(
            parts=[ThinkingPart("The reader asks about their secret.")], finish_reason="content_filter"
        )
    )
    monkeypatch.setattr(backend, "article_agent", lambda: agent)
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
