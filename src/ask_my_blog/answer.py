"""Answer a question with all articles in one prompt (version 1, no retrieval).

The model is any Pydantic AI model string, so the vendor and host can change
without code changes. The default runs on Amazon Bedrock.
"""

import argparse
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, create_model
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelNotFoundError,
    UnexpectedModelBehavior,
    UserError,
)
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.settings import ModelSettings

from ask_my_blog.articles import Article

# No start-up banner and no daily update check (a network call) from Pydantic AI.
# Pydantic AI reads these at the first agent run, so after the imports is early enough.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

DEFAULT_MODEL = "bedrock:global.anthropic.claude-haiku-5-5"
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
# Answers are at most 150 words. The rest leaves room for thinking, and stays
# under the 10,000-token output limit of small models such as Nova Micro.
DEFAULT_MAX_TOKENS = 8000
# Where Ollama listens on your own computer. Local models cost nothing.
LOCAL_OLLAMA_URL = "http://localhost:11434/v1"
FREE_PROVIDERS = {"ollama"}

INSTRUCTIONS = """\
You answer questions from readers of learnitmyway.com, a blog by one author. \
Answer only from the articles below. Write in the first person, as the author.

Rules:
- Use only facts that are in the articles. Do not add facts from your own knowledge.
- If the articles do not answer the question, say that the blog does not cover it, \
and give no sources.
- Some articles are old. If the advice may be out of date, say the year it was written.
- Some articles have moved to another site and only have a short note here. \
Say that, and give the link from the note. Do not guess what the full article says.
- List every article you used in "sources", by its URL. List none that you did not use.
- Keep the answer short: at most 150 words, in plain Markdown.

The articles follow. Each one is in an <article> element."""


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
    sources: list[Article]
    model: str
    usage: Usage
    cost_usd: float | None
    seconds: float


class AnswerError(RuntimeError):
    pass


def build_system(articles: list[Article]) -> str:
    parts = [INSTRUCTIONS]
    for a in articles:
        moved = f' moved_to="{a.external_url}"' if a.external_url else ""
        parts.append(
            f'<article title="{a.title}" date="{a.date}" url="{a.url}"{moved}>\n'
            f"{a.body}</article>"
        )
    return "\n\n".join(parts)


def answer_type(articles: list[Article]) -> type[BaseModel]:
    """The output the model must return. Sources can only be URLs of loaded articles."""
    url = Literal[tuple(a.url for a in articles)]  # type: ignore[valid-type]
    return create_model(
        "BlogAnswer",
        answer=(str, Field(description="The answer, in Markdown")),
        sources=(list[url], Field(description="URLs of the articles the answer uses")),
    )


def build_agent(
    articles: list[Article],
    model: str = DEFAULT_MODEL,
    effort: str | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> Agent:
    # The articles do not change between questions: cache them, not the one-off question.
    settings: ModelSettings = {"max_tokens": max_tokens, "cache": {"messages": False}}
    if effort:
        settings["thinking"] = effort
    if model.startswith("ollama:"):
        os.environ.setdefault("OLLAMA_BASE_URL", LOCAL_OLLAMA_URL)
    return Agent(
        model,
        instructions=build_system(articles),
        output_type=answer_type(articles),
        model_settings=settings,
        # Make the model client only when the agent runs, so tests need no AWS setup.
        defer_model_check=True,
    )


def cost_usd(messages: list[ModelMessage]) -> float | None:
    """Total cost of the run's model responses, or None if a model's price is unknown."""
    total = 0.0
    for message in messages:
        if isinstance(message, ModelResponse):
            if message.provider_name in FREE_PROVIDERS:
                continue
            try:
                total += float(message.cost().total_price)
            except LookupError:
                return None
    return total


def ask(agent: Agent, articles: list[Article], question: str) -> Answer:
    start = time.perf_counter()
    try:
        result = agent.run_sync(question)
    except UnexpectedModelBehavior as error:
        raise AnswerError(f"The model gave no usable answer: {error}") from error
    seconds = time.perf_counter() - start

    by_url = {a.url: a for a in articles}
    sources = [by_url[url] for url in dict.fromkeys(result.output.sources)]
    u = result.usage
    usage = Usage(
        input_tokens=u.input_tokens,
        output_tokens=u.output_tokens,
        cache_write_tokens=u.cache_write_tokens,
        cache_read_tokens=u.cache_read_tokens,
    )
    return Answer(
        question=question,
        text=result.output.answer.strip(),
        sources=sources,
        model=result.response.model_name or "unknown",
        usage=usage,
        cost_usd=cost_usd(result.all_messages()),
        seconds=seconds,
    )


# Errors that the command-line tools show as one short message, not a traceback.
CLI_ERRORS = (AnswerError, ModelAPIError, UserError)


def provider_error(error: Exception) -> tuple[str | None, str | None]:
    """The error code and message that the model provider sent, if any."""
    body = getattr(error, "body", None)
    if isinstance(body, dict) and isinstance(body.get("Error"), dict):
        return body["Error"].get("Code"), body["Error"].get("Message")
    return getattr(error, "provider_error_code", None), None


def explain(error: Exception, model: str) -> str:
    """A short message that says what went wrong and what to check, with the provider's own words."""
    on_aws = model.startswith("bedrock:")
    code, message = provider_error(error)
    said = f" The provider said: {code}: {message}" if code or message else ""
    if on_aws and code == "AccessDeniedException":
        return (
            "AWS accepted your sign-in but denied access to the model. Check that this AWS identity "
            "may call Bedrock (bedrock:InvokeModel), and that the account has access to the model "
            f"in the Bedrock console.{said}"
        )
    if isinstance(error, ModelAuthenticationError):
        if on_aws:
            return (
                "AWS did not accept your credentials. Sign in with `aws login --profile <name>`, "
                "then run `export AWS_PROFILE=<name>`. Old keys in AWS_ACCESS_KEY_ID or in the "
                f"default profile also cause this. `aws sts get-caller-identity` shows who you are.{said}"
            )
        return f"The model provider did not accept your credentials. Check the API key.{said}"
    if isinstance(error, ModelNotFoundError):
        hint = " Check in the Bedrock console that your account can use it in this region." if on_aws else ""
        return f"Model {model} was not found.{hint}{said}"
    return str(error)


def load_snapshot(path: Path) -> list[Article]:
    snapshot = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Article(**a) for a in snapshot["articles"]]


def format_answer(answer: Answer) -> str:
    lines = [answer.text, ""]
    if answer.sources:
        lines.append("Sources:")
        lines += [f"- [{a.title}]({a.url}) ({a.date})" for a in answer.sources]
    else:
        lines.append("Sources: none")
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a question from the blog articles.")
    parser.add_argument("question")
    add_model_arguments(parser)
    args = parser.parse_args()

    articles = load_snapshot(args.articles)
    agent = build_agent(articles, args.model, args.effort, args.max_tokens)
    try:
        answer = ask(agent, articles, args.question)
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None
    print(format_answer(answer))
