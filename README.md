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

Version 1 sends all articles and the question to Claude Haiku 5.5 in one prompt. The articles are cached, so questions after the first cost less. The answer lists its source articles with links and dates. The model can only cite URLs of loaded articles.

```bash
ant auth login   # or set ANTHROPIC_API_KEY
uv run ask "Is n8n worth trying?"
```

Options: `--articles` (default `articles.json`), `--model` (default `claude-haiku-5-5`), `--effort` (default `medium`). With `claude-opus-5-5` or `claude-sonnet-5-5`, a refused question is tried again on a fallback model. Haiku 5.5 has no fallback.

## Run the starter questions

`evals/starter_questions.json` holds 10 questions, each with the articles that should answer it.

```bash
uv run run-questions
```

This writes `results/one-prompt-<time>.json` and a Markdown report next to it. The report shows each answer, whether it cites the expected articles, and the cost and time per question.

## Test

```bash
BLOG_CONTENT_DIR=../learnitmyway/content/post uv run pytest
```

Without `BLOG_CONTENT_DIR`, the test against the real blog is skipped.

## CI

The CI workflow checks out learnitmyway into `blog/`, runs the tests, and uploads `articles.json` as a build artifact. Start it by hand with a `blog_ref` to load a different branch, tag or commit.
