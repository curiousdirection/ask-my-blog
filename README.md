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

Version 1 sends all articles and the question to the model in one prompt. The articles are cached, so questions after the first cost less. The answer lists its source articles with links and dates. The model can only cite URLs of loaded articles.

The code uses [Pydantic AI](https://ai.pydantic.dev/), so it is not tied to one model vendor. The default model is Claude Haiku 5.5 on Amazon Bedrock. Before the first run:

1. In the Amazon Bedrock console, make sure your account can use the model.
2. Sign in to AWS and choose the profile and region:

   ```bash
   aws login --profile <name>
   export AWS_PROFILE=<name> AWS_DEFAULT_REGION=eu-central-1
   ```

   Without `AWS_PROFILE`, the code uses your default AWS credentials. Credentials from `aws login` need `botocore[crt]`, which `uv sync` installs as a development dependency.

```bash
uv run ask "Is n8n worth trying?"
```

Options: `--articles` (default `articles.json`), `--model` (default `bedrock:global.anthropic.claude-haiku-5-5`), `--effort` (thinking effort; default: the model's own). `--model` takes any [Pydantic AI model string](https://ai.pydantic.dev/models/overview/), for example `bedrock:global.amazon.nova-2-lite-v1:0`. Only the Bedrock extra is installed; another provider needs its extra, for example `pydantic-ai-slim[ollama]`.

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
