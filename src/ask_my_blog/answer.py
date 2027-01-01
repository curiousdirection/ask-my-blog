"""Answer a question from the blog article that the reader has open.

The model is any Pydantic AI model string, so the vendor and host can change
without code changes.
"""

import argparse
import json
import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from botocore.exceptions import BotoCoreError
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelNotFoundError,
    UnexpectedModelBehavior,
    UserError,
)
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart
from pydantic_ai.models.bedrock import BedrockModelSettings
from pydantic_ai.run import AgentRunResult
from pydantic_ai.settings import ModelSettings

from ask_my_blog.articles import Article

# No start-up banner and no daily update check (a network call) from Pydantic AI.
# Pydantic AI reads these at the first agent run, so after the imports is early enough.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

DEFAULT_MODEL = "bedrock:global.amazon.ergo-1.0"
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
NOVA_EFFORTS = ["low", "medium"]  # "high" does not allow a limit on the output tokens
DEFAULT_MAX_TOKENS = 8000

ARTICLE_INSTRUCTIONS = """\
You answer questions from a reader of learnitmyway.com, a blog by David. \
The reader has the article below open, and asks about it. Answer only from this article. \
Write about the author in the third person: in each answer, call him "David" at the first mention, then "he". \
Do not write as David.

Rules:
- Use only facts that are in the article. Do not add facts from your own knowledge.
- Do not give your own opinions or advice. Give only opinions and advice that are in the article, \
and say that they are David's.
- If the article does not answer the question, say that the article does not cover it.
- If the advice may be out of date, say the year it was written.
- Keep the answer short: at most 150 words, in plain Markdown.

The article follows, in an <article> element."""

FOLLOW_UP_RULES = """\
The reader asks a follow-up question. Use the earlier questions and answers only to understand it. \
An earlier answer can be wrong, so check its facts in the article."""

FOLLOW_UP_INSTRUCTIONS = f"{FOLLOW_UP_RULES} If it was wrong, say so."


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int


@dataclass(frozen=True)
class Answer:
    question: str
    text: str
    model: str
    usage: Usage
    cost_usd: float | None
    seconds: float


class AnswerError(RuntimeError):
    pass


def article_element(article: Article) -> str:
    moved = f' moved_to="{article.external_url}"' if article.external_url else ""
    return (
        f'<article title="{article.title}" date="{article.date}" url="{article.url}"{moved}>\n'
        f"{article.body}</article>"
    )


def build_article_system(article: Article, is_follow_up: bool = False) -> str:
    parts = [ARTICLE_INSTRUCTIONS, article_element(article)]
    if is_follow_up:
        parts.append(FOLLOW_UP_INSTRUCTIONS)
    return "\n\n".join(parts)


def build_history(earlier: Sequence[tuple[str, str]]) -> list[ModelMessage]:
    history: list[ModelMessage] = []
    for question, answer in earlier:
        history += [ModelRequest.user_text_prompt(question), ModelResponse(parts=[TextPart(answer)])]
    return history


def model_settings(model: str, effort: str | None, max_tokens: int) -> ModelSettings:
    settings: ModelSettings = {"max_tokens": max_tokens}
    if effort and "nova-2-lite" in model:
        # Pydantic AI 2.82 ignores "thinking" for Nova 2 Lite without a warning, so send Amazon's own field.
        # https://docs.aws.amazon.com/nova/latest/nova2-userguide/extended-thinking.html
        if effort not in NOVA_EFFORTS:
            raise UserError(f"Nova 2 Lite: use --effort {' or '.join(NOVA_EFFORTS)}, not {effort}.")
        reasoning = {"type": "enabled", "maxReasoningEffort": effort}
        return BedrockModelSettings(
            **settings, bedrock_additional_model_requests_fields={"reasoningConfig": reasoning}
        )
    if effort:
        settings["thinking"] = effort
    return settings


def build_article_agent(
    model: str = DEFAULT_MODEL,
    effort: str | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> Agent:
    """The one-article agent. `ask_article` gives it the instructions with the open article."""
    # Readers ask different questions about the same article: cache the article, not the question.
    settings: ModelSettings = {**model_settings(model, effort, max_tokens), "cache": {"messages": False}}
    # By default, Pydantic AI calls the model again after an empty answer, and one question then costs two calls.
    return Agent(model, model_settings=settings, retries=0, defer_model_check=True)


def cost_usd(messages: list[ModelMessage]) -> float | None:
    """Total cost of the run's model responses, or None if a model's price is unknown."""
    total = 0.0
    for message in messages:
        if isinstance(message, ModelResponse):
            try:
                total += float(message.cost().total_price)
            except LookupError:
                return None
    return total


def ask_article(
    agent: Agent, article: Article, question: str, earlier: Sequence[tuple[str, str]] = ()
) -> Answer:
    """Answer from the whole article that the reader has open. The agent is from `build_article_agent`.

    `earlier` has the earlier (question, answer) pairs of the chat, the oldest first.
    """
    start = time.perf_counter()
    result = run_agent(
        agent,
        question,
        instructions=build_article_system(article, is_follow_up=bool(earlier)),
        message_history=build_history(earlier),
    )
    seconds = time.perf_counter() - start
    # The output is plain text, so Pydantic AI does not notice when the end is missing.
    if result.response.finish_reason == "length":
        raise AnswerError("The answer was cut off. Use a higher --max-tokens.")
    return Answer(
        question=question,
        text=result.output.strip(),
        model=result.response.model_name or "unknown",
        usage=run_usage(result),
        cost_usd=cost_usd(result.new_messages()),
        seconds=seconds,
    )


def run_agent(agent: Agent, question: str, **per_run) -> AgentRunResult:
    try:
        return agent.run_sync(question, **per_run)
    except UnexpectedModelBehavior as error:
        raise AnswerError(f"The model gave no usable answer: {error}") from error


def run_usage(result: AgentRunResult) -> Usage:
    u = result.usage
    return Usage(
        input_tokens=u.input_tokens,
        output_tokens=u.output_tokens,
        cache_write_tokens=u.cache_write_tokens,
        cache_read_tokens=u.cache_read_tokens,
    )


# Errors that the command-line tools show as one short message, not a traceback.
# Pydantic AI does not wrap some AWS errors, such as missing credentials: those are BotoCoreError.
CLI_ERRORS = (AnswerError, ModelAPIError, UserError, BotoCoreError)


def provider_error(error: Exception) -> tuple[str | None, str | None]:
    """The error code and message that the model provider sent, if any."""
    body = getattr(error, "body", None)
    body = body if isinstance(body, dict) else {}
    if "Error" in body:  # Amazon Bedrock
        return body["Error"].get("Code"), body["Error"].get("Message")
    return body.get("code") or getattr(error, "provider_error_code", None), body.get("message")


def explain(error: Exception, model: str) -> str:
    """A short message that says what went wrong and what to check, with the provider's own words."""
    code, message = provider_error(error)
    said = f" The provider said: {code}: {message}" if code or message else ""
    if model.startswith("bedrock:") and isinstance(error, (ModelAuthenticationError, BotoCoreError)):
        return (
            "AWS did not accept the request. Check that you are logged in (aws login), that AWS_PROFILE is set, "
            f"and that your account has access to the model.{said or f' AWS said: {error}'}"
        )
    if isinstance(error, ModelAuthenticationError):
        return f"The model provider did not accept your credentials. Check the API key (OPENAI_API_KEY).{said}"
    if isinstance(error, ModelNotFoundError):
        return f"Model {model} was not found.{said}"
    return str(error)


def load_snapshot(path: Path) -> list[Article]:
    snapshot = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Article(**a) for a in snapshot["articles"]]


def find_article(articles: list[Article], url: str) -> Article | None:
    return next((a for a in articles if a.url.rstrip("/") == url.rstrip("/")), None)


def format_answer(answer: Answer) -> str:
    lines = [answer.text]
    cost = f"${answer.cost_usd:.4f}" if answer.cost_usd is not None else "unknown"
    u = answer.usage
    lines += [
        "",
        f"{answer.model}, {answer.seconds:.1f} s, cost {cost} "
        f"(tokens: {u.input_tokens} in, {u.cache_write_tokens} cache write, "
        f"{u.cache_read_tokens} cache read, {u.output_tokens} out)",
    ]
    return "\n".join(lines)


def add_model_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--articles", type=Path, default=Path("articles.json"), help="output of load-articles")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="a Pydantic AI model string")
    parser.add_argument("--effort", choices=EFFORTS, help="thinking effort; default: the model's own")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS, help="most output tokens per answer")


def next_question() -> str:
    try:
        return input("\nFollow-up question (Enter to stop): ").strip()
    except EOFError:
        return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a question from the blog articles.")
    parser.add_argument("question")
    parser.add_argument("--article", metavar="URL", required=True, help="the article that the reader has open")
    parser.add_argument("--chat", action="store_true", help="ask for a follow-up question after each answer")
    add_model_arguments(parser)
    args = parser.parse_args()

    articles = load_snapshot(args.articles)
    article = find_article(articles, args.article)
    if article is None:
        parser.error(f"{args.article} is not in {args.articles}")
    try:
        agent = build_article_agent(args.model, args.effort, args.max_tokens)
        question, earlier = args.question, []
        while question:
            answer = ask_article(agent, article, question, earlier)
            print(format_answer(answer))
            earlier.append((question, answer.text))
            question = next_question() if args.chat else ""
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None
