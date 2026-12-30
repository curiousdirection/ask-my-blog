# Ask my blog

A question box for [learnitmyway.com](https://learnitmyway.com/) that answers from the blog articles.

<img src="docs/question-box.png" width="300" alt="The question box on a phone. A reader asked: can I choose my own short link? The answer says that the article does not cover it.">

## Architecture

![Architecture: the question box calls a Lambda function, which counts the question in DynamoDB, asks a model on Amazon Bedrock, and saves the question and answer in CloudWatch. GitHub Actions deploys the code and the articles.](docs/architecture.svg)

## Set up

You need [uv](https://docs.astral.sh/uv/) and a checkout of the blog:

```bash
git clone https://github.com/curiousdirection/learnitmyway ../learnitmyway
uv sync
uv run load-articles ../learnitmyway/content/post
```

The last command writes the articles to `articles.json`. Run it again when the blog changes.

## AWS

The default model, Amazon Ergo 1.0, runs on Amazon Bedrock. Set the region once:

```bash
aws configure set region eu-north-1 --profile playground
```

Then log in:

```bash
aws login --profile playground
export AWS_PROFILE=playground
```

## Ask about one article

The question box uses this version. It sends the whole article to the model.

```bash
uv run ask --version one-article --article https://learnitmyway.com/n8n-first-impressions/ "is it worth trying?"
```

## Ask about the whole blog (in progress)

This works on the command line only. The question box cannot use it yet.

```bash
uv run ask "Is n8n worth trying?"
```

It searches the articles and sends the 8 best parts to the model. The answer lists its sources. To send all articles without a search, add `--version one-prompt`.

## Options

| Option | What it does | Default |
|---|---|---|
| `--version` | `one-article`, `knowledge-base` (search) or `one-prompt` (all articles) | `knowledge-base` |
| `--article` | The article URL, for `one-article` only | none |
| `--top` | Number of parts to send, for `knowledge-base` only | 8 |
| `--model` | Any [Pydantic AI model](https://ai.pydantic.dev/models/overview/) on Bedrock or OpenAI. OpenAI needs `OPENAI_API_KEY` | `bedrock:global.amazon.ergo-1.0` |
| `--effort` | How much the model thinks: `low` to `max` | the model's own |
| `--max-tokens` | Longest output | 8000 |
| `--articles` | The file from `load-articles` | `articles.json` |

## Evals

Each command writes a report to `results/`. Use `--note` to say what you changed, and commit before you run.

| Command | What it checks | Calls a model |
|---|---|---|
| `uv run run-questions --version one-article` | Answers about one article (30 questions) | Yes |
| `uv run run-questions` | Answers about the whole blog (12 questions) | Yes |
| `uv run test-judge` | If the judge, a model that grades answers, agrees with the checked grades | Yes |
| `uv run run-search` | If the search finds the right parts. Add `--search vector` to search by meaning | No |

10 of the one-article questions are held out: do not use them to improve the prompt. Add `--held-out no` to leave them out.

## Test

```bash
BLOG_CONTENT_DIR=../learnitmyway/content/post uv run pytest
```

Without `BLOG_CONTENT_DIR`, the tests that need the real blog are skipped.

## Deploy

GitHub deploys to AWS Lambda after each merge to `main`, and once a day. See [infra/README.md](infra/README.md).
