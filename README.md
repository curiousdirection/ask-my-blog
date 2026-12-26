# Ask my blog

A question box for [learnitmyway.com](https://learnitmyway.com/) that answers from the blog articles.

## Load the articles

The loader reads the Markdown files in `content/post` of a [learnitmyway](https://github.com/curiousdirection/learnitmyway) checkout. It removes the front matter and keeps the title, date, URL, excerpt and body of each article. It writes them to `articles.json` with the learnitmyway commit they came from.

```bash
git clone https://github.com/curiousdirection/learnitmyway ../learnitmyway
uv sync
uv run load-articles ../learnitmyway/content/post
```

## Ask a question

There are three versions. Select one with `--version`:

- `one-article`: sends the whole article that the reader has open. Select the article with `--article`. It needs no search, and the answer lists no sources.
- `knowledge-base` (default): splits each article into chunks at its headings ([why](docs/decisions/0002-chunk-articles-at-headings.md)) and searches the chunks with SQLite full-text search ([why SQLite](docs/decisions/0001-search-with-sqlite-fts5.md)). It sends only the best chunks to the model. If the search finds nothing, it does not call the model.
- `one-prompt`: sends all articles to the model in one prompt. Some models cache the articles, so questions after the first cost less. Nova 2 Lite did not cache them in [our run](results/one-prompt-20261223T155703Z.md).

For the two versions that use the whole blog, the answer lists its source articles with links and dates. The model can only cite URLs of articles that it received.

The code uses [Pydantic AI](https://ai.pydantic.dev/), so it is not tied to one model vendor. The default model is Amazon Nova 2 Lite on Amazon Bedrock.

Before the first run, set the AWS region:

```bash
aws configure set region eu-north-1 --profile playground
```

Log in to AWS:

```bash
aws login --profile playground
export AWS_PROFILE=playground
```

Then ask:

```bash
uv run ask --version one-article --article https://learnitmyway.com/n8n-first-impressions/ "is it worth trying?"
uv run ask "Is n8n worth trying?"
uv run ask --version one-prompt "Is n8n worth trying?"
```

Options: `--version` (default `knowledge-base`), `--top` (number of chunks that `knowledge-base` sends; default 8), `--articles` (default `articles.json`), `--model` (default `bedrock:global.amazon.nova-2-lite-v1:0`), `--effort` (thinking effort; default: the model's own), `--max-tokens` (default 8000). `--model` takes any [Pydantic AI model string](https://ai.pydantic.dev/models/overview/), for example `openai:gpt-5-nano`. The OpenAI and Amazon Bedrock providers are installed; another provider, such as Ollama, needs its Pydantic AI extra in `pyproject.toml`.

To use GPT-6 Luna on the OpenAI API:

1. Make an API key at [platform.openai.com](https://platform.openai.com/). Set a low monthly budget there.
2. Set the key without saving it in your shell history: `read -s OPENAI_API_KEY && export OPENAI_API_KEY`
3. Add `--model openai:gpt-6-luna` to the command.

## Run the starter questions

`evals/starter_questions.json` holds 12 questions that a visitor could ask without knowing the articles. Each one has the articles and the sections that should answer it.

```bash
uv run run-questions --note "send 12 chunks, not 8" --top 12
```

Use `--note` to say what you changed. Each result keeps the note and the git commit, so the results are also a changelog. Commit your changes before a run: if you did not, the commit ends with `+changes` and does not show what ran.

This command also takes the same options as `ask`. It writes `results/<version>-<time>.json` and a Markdown report next to it. The report shows each answer, whether it cites the expected articles, and the cost and time per question. For `knowledge-base`, it also shows if the search found the expected articles. This separates a search failure from a model failure.

## Run the questions about one article

`evals/article_questions.json` holds 30 questions that a visitor could ask while they read an article.

```bash
uv run run-questions --version one-article --note "first run"
```

The report shows each answer next to a description of a good answer. It does not judge the answers: read them yourself. It marks the held-out questions.

- `sections`: where the answer is. An empty list means that the article does not answer the question, and the model must say so.
- `held_out`: do not use these questions to change the prompt. Use them only to check that a change also helps with other questions.

## Measure the search

```bash
uv run run-search --note "index the excerpt"
uv run run-search --search vector --note "a different embedding model"
```

`--search text` (default) matches words. `--search vector` matches meaning, with a local embedding model that the first run downloads ([why](docs/decisions/0003-search-vectors-in-memory.md)).

This command is free, because it does not call the model that writes the answers. After you change the search, run it before `run-questions`, which costs money. It writes `results/search-<time>.md`, which shows:

- **Recall:** the part of the expected sections that the search finds, for 8, 12 and 20 chunks.
- **Mean reciprocal rank:** how high the first expected section is. 1 is best.
- **Words sent:** more chunks can find more sections, but they send more text to the model.

Questions without expected sections are left out.

## Test

```bash
BLOG_CONTENT_DIR=../learnitmyway/content/post uv run pytest
```

Without `BLOG_CONTENT_DIR`, the test against the real blog is skipped.

## CI

The CI workflow checks out learnitmyway into `blog/`, runs the tests, and uploads `articles.json` as a build artifact. Start it by hand with a `blog_ref` to load a different branch, tag or commit.

## Decisions

- which model to start with
  - no: ollama local qwen3:8b 
    - didn't finish after 5 mins 
  - no: bedrock:global.openai.gpt-6-luna 
    - denied by aws
  - yes, since 2026-12-26: bedrock:global.amazon.nova-2-lite-v1:0
    - no secret to manage
    - one article is much less text than all articles
    - con: get's throttled in the one-prompt version, because we are sending about 36000 tokens
    - not known yet: the answer quality with one article
  - was the default until 2026-12-26: gpt-6-luna on the OpenAI API
    - works fine
    - con: secret management
  - revist when
    - creating knowledge base
