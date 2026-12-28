"""The question box backend: a web app that streams answers from AWS Lambda."""

import json
import logging
import time
from collections.abc import AsyncIterator
from functools import cache
from pathlib import Path
from typing import Annotated

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelQuotaExceededError, ModelRateLimitError, RunTimedOut
from pydantic_ai.models import infer_model
from pydantic_ai.providers.bedrock import BedrockProvider
from starlette.applications import Starlette
from starlette.requests import Request as HttpRequest
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from ask_my_blog.answer import (
    CLI_ERRORS,
    DEFAULT_MODEL,
    Answer,
    AnswerError,
    build_article_agent,
    find_article,
    load_snapshot,
    stream_article,
)
from ask_my_blog.articles import SITE_URL, Article
from ask_my_blog.limits import LimitReached, Limits

ALLOWED_ORIGINS = [SITE_URL, "https://preview--learnitmyway.netlify.app"]
MAX_QUESTION_LENGTH = 500
# Ergo thinks before it answers, and the thinking counts: with 3000, it once used all tokens and wrote no answer.
MAX_TOKENS = 8192
MODEL_TIMEOUT_SECONDS = 25
MODEL_ERRORS = (*CLI_ERRORS, RunTimedOut)

logger = logging.getLogger(__name__)


class Request(BaseModel):
    model_config = ConfigDict(strict=True)

    article: str
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_LENGTH)
    ]


@cache
def articles() -> list[Article]:
    return load_snapshot(Path("articles.json"))


@cache
def limits() -> Limits:
    return Limits.from_environment()


def bedrock_client():
    # Without total_max_attempts=1, boto3 waits and tries again when AWS says "too many requests".
    config = Config(
        retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=MODEL_TIMEOUT_SECONDS
    )
    return boto3.client("bedrock-runtime", config=config)


@cache
def article_agent() -> Agent:
    agent = build_article_agent(max_tokens=MAX_TOKENS)
    agent.model = infer_model(DEFAULT_MODEL, lambda _: BedrockProvider(bedrock_client=bedrock_client()))
    return agent


async def answer_question(http_request: HttpRequest) -> Response:
    # CORS only stops other sites from reading the answer: without this check, their requests still cost money.
    if http_request.headers.get("origin") not in ALLOWED_ORIGINS:
        return error(403, "origin_not_allowed")
    try:
        request = Request.model_validate_json(await http_request.body())
    except ValidationError:
        return error(400, "invalid_request")
    article = find_article(articles(), request.article)
    if article is None:
        return error(404, "article_not_found")
    try:
        limits().count_question(visitor_ip(http_request))
    except LimitReached as limit:
        return error(429, limit.code)
    except (BotoCoreError, ClientError):
        logger.exception("The question was not counted")
        return error(500, "counter_error")
    start = time.perf_counter()
    pieces = stream_article(article_agent(), article, request.question, MODEL_TIMEOUT_SECONDS)
    # The status code goes out before the first piece, so wait for that piece to know if the model works.
    try:
        first = await anext(pieces)
    except MODEL_ERRORS as failure:
        return error(*log_failure(failure))
    first_text_seconds = time.perf_counter() - start
    return OneTaskStreamingResponse(
        answer_lines(article, first, pieces, first_text_seconds), media_type="application/x-ndjson"
    )


async def answer_lines(
    article: Article, first: str | Answer, pieces: AsyncIterator[str | Answer], first_text_seconds: float
) -> AsyncIterator[str]:
    """One JSON object per line: {"text"} for each piece, then {"model"} at the end, or {"error"}."""
    try:
        piece = first
        while isinstance(piece, str):
            yield line({"text": piece})
            piece = await anext(pieces)
    except MODEL_ERRORS as failure:
        _, code = log_failure(failure)
        yield line({"error": code})
        return
    print(
        json.dumps(
            {
                "article": article.url,
                "first_text_seconds": first_text_seconds,
                "seconds": piece.seconds,
                "cost_usd": piece.cost_usd,
            }
        )
    )
    yield line({"model": piece.model})


class OneTaskStreamingResponse(StreamingResponse):
    # Starlette sends the pieces from a second task, but Pydantic AI must start and end a run in the same task.
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.stream_response(send)


def visitor_ip(http_request: HttpRequest) -> str:
    # The Lambda Web Adapter always sets this header itself, so a caller can't fake it, unlike x-forwarded-for.
    return json.loads(http_request.headers["x-amzn-request-context"])["http"]["sourceIp"]


def log_failure(failure: Exception) -> tuple[int, str]:
    if isinstance(failure, (ModelRateLimitError, ModelQuotaExceededError)):
        logger.error("AWS limit reached", exc_info=failure)
        return 429, "too_many_requests"
    if isinstance(failure, (AnswerError, RunTimedOut)):
        # No text or traceback: they can contain what the model wrote about the question.
        logger.error("The model gave no usable answer: %s", type(failure.__cause__ or failure).__name__)
    else:
        logger.error("The model call failed", exc_info=failure)
    return 502, "model_error"


def line(content: dict) -> str:
    return json.dumps(content, ensure_ascii=False) + "\n"


def error(status: int, code: str) -> Response:
    return JSONResponse({"error": code}, status)


app = Starlette(routes=[Route("/", answer_question, methods=["POST"])])
