"""Answer a question from the blog articles.

Two modes: "search" (version 2) sends only the article parts that best match the
question; "all" (version 1) sends all articles in one prompt.

The model is any Pydantic AI model string, so the vendor and host can change
without code changes. The default is GPT-6 Luna on the OpenAI API.
"""

import argparse
import json
import os
import time
from dataclasses import dataclass, field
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
from ask_my_blog.search import DEFAULT_TOP, Part, SearchIndex

# No start-up banner and no daily update check (a network call) from Pydantic AI.
# Pydantic AI reads these at the first agent run, so after the imports is early enough.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

DEFAULT_MODEL = "openai:gpt-6-luna"
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
DEFAULT_MAX_TOKENS = 8000
MODES = ["search", "all"]

ROLE = """\
You answer questions from readers of learnitmyway.com, a blog by one author. \
Write in the first person, as the author."""

RULES = """\
Rules:
- Use only facts that are in the articles. Do not add facts from your own knowledge.
- If the articles do not answer the question, say that the blog does not cover it, \
and give no sources.
- Some articles are old. If the advice may be out of date, say the year it was written.
- Some articles have moved to another site and only have a short note here. \
Say that, and give the link from the note. Do not guess what the full article says. \
List the note in "sources".
- If more than one article covers the question, mention each one, for example the same \
topic in two languages, or an older article that moved.
- List every article you used in "sources", by its URL. List none that you did not use.
- Keep the answer short: at most 150 words, in plain Markdown."""

# Version 1: every article, in the instructions, so the model provider can cache them.
INSTRUCTIONS = f"""{ROLE} Answer only from the articles below.

{RULES}

The articles follow. Each one is in an <article> element."""

# Version 2: the same rules; the parts that a search found come with each question.
SEARCH_INSTRUCTIONS = f"""{ROLE} Answer only from the article parts in the message. \
A text search chose them as the best match for the question, so some may not be relevant.

{RULES}

Each part is in a <part> element with the title, date and URL of its article."""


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
    # The articles of the parts that the search sent to the model (search mode only).
    retrieved: list[Article] = field(default_factory=list)


class AnswerError(RuntimeError):
    pass


def build_system(articles: list[Article]) -> str:
    parts = [INSTRUCTIONS]
    for a in articles:
        parts.append(f"<article {_attributes(a)}>\n{a.body}</article>")
    return "\n\n".join(parts)


def build_search_prompt(question: str, parts: list[Part]) -> str:
    blocks = []
    for p in parts:
        heading = f' heading="{p.heading}"' if p.heading else ""
        blocks.append(f"<part {_attributes(p.article)}{heading}>\n{p.text}\n</part>")
    found = "\n\n".join(blocks) if blocks else "(The search found no parts.)"
    return f"{found}\n\nQuestion: {question}"


def _attributes(a: Article) -> str:
    moved = f' moved_to="{a.external_url}"' if a.external_url else ""
    return f'title="{a.title}" date="{a.date}" url="{a.url}"{moved}'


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
    mode: str = "search",
) -> Agent:
    # The articles do not change between questions: cache them, not the one-off question.
    settings: ModelSettings = {"max_tokens": max_tokens, "cache": {"messages": False}}
    if effort:
        settings["thinking"] = effort
    return Agent(
        model,
        instructions=SEARCH_INSTRUCTIONS if mode == "search" else build_system(articles),
        output_type=answer_type(articles),
        model_settings=settings,
        # Make the model client only when the agent runs, so tests need no API key.
        defer_model_check=True,
    )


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


def ask(
    agent: Agent,
    articles: list[Article],
    question: str,
    index: SearchIndex | None = None,
    top: int = DEFAULT_TOP,
) -> Answer:
    """Answer the question. With an index, send only the best parts with it (search mode)."""
    start = time.perf_counter()
    parts = index.search(question, top) if index else []
    prompt = build_search_prompt(question, parts) if index else question
    try:
        result = agent.run_sync(prompt)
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
        retrieved=list({p.article.url: p.article for p in parts}.values()),
    )


# Errors that the command-line tools show as one short message, not a traceback.
CLI_ERRORS = (AnswerError, ModelAPIError, UserError)


def provider_error(error: Exception) -> tuple[str | None, str | None]:
    """The error code and message that the model provider sent, if any."""
    body = getattr(error, "body", None)
    body = body if isinstance(body, dict) else {}
    return body.get("code") or getattr(error, "provider_error_code", None), body.get("message")


def explain(error: Exception, model: str) -> str:
    """A short message that says what went wrong and what to check, with the provider's own words."""
    code, message = provider_error(error)
    said = f" The provider said: {code}: {message}" if code or message else ""
    if isinstance(error, ModelAuthenticationError):
        return f"The model provider did not accept your credentials. Check the API key (OPENAI_API_KEY).{said}"
    if isinstance(error, ModelNotFoundError):
        return f"Model {model} was not found.{said}"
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
    parser.add_argument("--mode", choices=MODES, default="search", help="search: best parts only; all: every article")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP, help="parts to send in search mode")


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a question from the blog articles.")
    parser.add_argument("question")
    add_model_arguments(parser)
    args = parser.parse_args()

    articles = load_snapshot(args.articles)
    agent = build_agent(articles, args.model, args.effort, args.max_tokens, args.mode)
    index = SearchIndex(articles) if args.mode == "search" else None
    try:
        answer = ask(agent, articles, args.question, index, args.top)
    except CLI_ERRORS as error:
        raise SystemExit(f"Error: {explain(error, args.model)}") from None
    print(format_answer(answer))
