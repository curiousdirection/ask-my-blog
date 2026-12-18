"""Answer a question with all articles in one prompt (version 1, no retrieval)."""

import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path

import anthropic

from ask_my_blog.articles import Article

DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_EFFORT = "medium"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models with a server-side fallback when they refuse. Haiku 5.5 has none.
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}

# US dollars per million tokens: input, output, cache write (5-minute), cache read.
# Source: Anthropic pricing, December 2026. Haiku 5.5 prices are for prompts of
# 100K tokens or fewer. Fallback models are listed so a fallback answer still gets a cost.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10),
    "claude-sonnet-5": (2.00, 10.00, 2.50, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
    "claude-opus-5": (5.00, 25.00, 6.25, 0.50),
    "claude-opus-4-8": (5.00, 25.00, 6.25, 0.50),
}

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


def answer_schema(articles: list[Article]) -> dict:
    return {
        "type": "object",
        "properties": {
            "answer": {"type": "string"},
            "sources": {
                "type": "array",
                "items": {"type": "string", "enum": [a.url for a in articles]},
            },
        },
        "required": ["answer", "sources"],
        "additionalProperties": False,
    }


def cost_usd(model: str, usage: Usage) -> float | None:
    prices = PRICES.get(model)
    if prices is None:
        return None
    input_price, output_price, write_price, read_price = prices
    return (
        usage.input_tokens * input_price
        + usage.output_tokens * output_price
        + usage.cache_write_tokens * write_price
        + usage.cache_read_tokens * read_price
    ) / 1_000_000


def ask(
    client: anthropic.Anthropic,
    articles: list[Article],
    question: str,
    model: str = DEFAULT_MODEL,
    effort: str = DEFAULT_EFFORT,
) -> Answer:
    fallback = {"betas": [FALLBACK_BETA], "fallbacks": "default"} if model in FALLBACK_MODELS else {}
    start = time.perf_counter()
    response = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        **fallback,
        # The articles do not change between questions, so cache them.
        system=[{"type": "text", "text": build_system(articles), "cache_control": {"type": "ephemeral"}}],
        output_config={
            "effort": effort,
            "format": {"type": "json_schema", "schema": answer_schema(articles)},
        },
        messages=[{"role": "user", "content": question}],
    )
    seconds = time.perf_counter() - start

    if response.stop_reason == "refusal":
        raise AnswerError(f"The model refused: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise AnswerError("The answer was cut off at max_tokens")

    text = next(b.text for b in response.content if b.type == "text")
    data = json.loads(text)
    by_url = {a.url: a for a in articles}
    sources = [by_url[url] for url in dict.fromkeys(data["sources"])]

    u = response.usage
    usage = Usage(
        input_tokens=u.input_tokens,
        output_tokens=u.output_tokens,
        cache_write_tokens=u.cache_creation_input_tokens or 0,
        cache_read_tokens=u.cache_read_input_tokens or 0,
    )
    return Answer(
        question=question,
        text=data["answer"].strip(),
        sources=sources,
        model=response.model,
        usage=usage,
        cost_usd=cost_usd(response.model, usage),
        seconds=seconds,
    )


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
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--effort", default=DEFAULT_EFFORT, choices=["low", "medium", "high", "xhigh", "max"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a question from the blog articles.")
    parser.add_argument("question")
    add_model_arguments(parser)
    args = parser.parse_args()

    articles = load_snapshot(args.articles)
    answer = ask(anthropic.Anthropic(), articles, args.question, args.model, args.effort)
    print(format_answer(answer))
