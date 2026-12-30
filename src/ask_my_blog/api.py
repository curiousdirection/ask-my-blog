"""The question box backend: an AWS Lambda function behind a function URL."""

import base64
import json
import logging
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, ValidationError
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelQuotaExceededError, ModelRateLimitError
from pydantic_ai.models import infer_model
from pydantic_ai.providers.bedrock import BedrockProvider

from ask_my_blog.answer import (
    CLI_ERRORS,
    DEFAULT_MODEL,
    AnswerError,
    ask_article,
    build_article_agent,
    find_article,
    load_snapshot,
)
from ask_my_blog.articles import SITE_URL, Article
from ask_my_blog.limits import LimitReached, Limits

ALLOWED_ORIGINS = [SITE_URL, "https://preview--learnitmyway.netlify.app"]
MAX_QUESTION_LENGTH = 500
MAX_QUESTIONS_PER_CHAT = 5
# The prompt asks for 150 words, so this only cuts an unusually long answer or a request that someone wrote by hand.
MAX_EARLIER_ANSWER_LENGTH = 2000
# Ergo thinks before it answers, and the thinking counts: with 3000, it once used all tokens and wrote no answer.
MAX_TOKENS = 8192
MODEL_TIMEOUT_SECONDS = 25

logger = logging.getLogger(__name__)


Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_LENGTH)
]


class EarlierMessage(BaseModel):
    model_config = ConfigDict(strict=True)

    question: Question
    answer: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1),
        AfterValidator(lambda answer: answer[:MAX_EARLIER_ANSWER_LENGTH]),
    ]


class Request(BaseModel):
    model_config = ConfigDict(strict=True)

    article: str
    question: Question
    # The browser keeps the chat, so the sender can change these messages.
    earlier: Annotated[list[EarlierMessage], Field(max_length=MAX_QUESTIONS_PER_CHAT - 1)] = []


class Rating(BaseModel):
    model_config = ConfigDict(strict=True)

    answer_id: UUID
    rating: Literal["up", "down"]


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


def handler(event: dict, context: object) -> dict:
    # CORS only stops other sites from reading the answer: without this check, their requests still cost money.
    if event["headers"].get("origin") not in ALLOWED_ORIGINS:
        return error(403, "origin_not_allowed")
    if event["requestContext"]["http"]["method"] != "POST":
        return error(405, "method_not_allowed")
    try:
        request = TypeAdapter(Request | Rating).validate_json(body(event))
    except ValidationError:
        return error(400, "invalid_request")
    # A caller can fake the x-forwarded-for header, but not sourceIp.
    ip = event["requestContext"]["http"]["sourceIp"]
    if isinstance(request, Rating):
        if refusal := count(limits().count_rating, ip):
            return refusal
        save(answer_id=str(request.answer_id), rating=request.rating)
        return response(200, {})
    article = find_article(articles(), request.article)
    if article is None:
        return error(404, "article_not_found")
    if refusal := count(limits().count_question, ip):
        return refusal
    try:
        earlier = [(message.question, message.answer) for message in request.earlier]
        answer = ask_article(article_agent(), article, request.question, earlier)
    except (ModelRateLimitError, ModelQuotaExceededError):
        logger.exception("AWS limit reached")
        save_question(article, request, error="too_many_requests")
        return error(429, "too_many_requests")
    except AnswerError as failure:
        # No text or traceback: they can contain what the model wrote about the question.
        logger.error("The model gave no usable answer: %s", type(failure.__cause__ or failure).__name__)
        save_question(article, request, error="model_error")
        return error(502, "model_error")
    except CLI_ERRORS:
        logger.exception("The model call failed")
        save_question(article, request, error="model_error")
        return error(502, "model_error")
    answer_id = str(uuid4())
    save_question(
        article,
        request,
        answer_id=answer_id,
        answer=answer.text,
        model=answer.model,
        seconds=answer.seconds,
        cost_usd=answer.cost_usd,
    )
    return response(200, {"answer_id": answer_id, "answer": answer.text, "model": answer.model})


def count(count_one: Callable[[str], None], ip: str) -> dict | None:
    """Count a question or a rating. Returns the error response if the visitor can't send it."""
    try:
        count_one(ip)
    except LimitReached as limit:
        return error(429, limit.code)
    except (BotoCoreError, ClientError):
        logger.exception("The request was not counted")
        return error(500, "counter_error")
    return None


def save_question(article: Article, request: Request, **result: str | float | None) -> None:
    # Without the earlier messages, nobody can judge the answer to a question such as "Why?".
    chat = {"earlier": [message.model_dump() for message in request.earlier]} if request.earlier else {}
    save(article=article.url, question=request.question, **chat, **result)


def save(**fields: str | float | list[dict[str, str]] | None) -> None:
    # The Lambda log adds the time and deletes the line after 30 days.
    # The privacy policy promises 30 days and no IP address.
    print(json.dumps(fields, ensure_ascii=False))


def body(event: dict) -> str | bytes:
    text = event.get("body") or ""
    return base64.b64decode(text) if event.get("isBase64Encoded") else text


def error(status: int, code: str) -> dict:
    return response(status, {"error": code})


def response(status: int, content: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(content, ensure_ascii=False),
    }
