# Ask my blog

An AI chat for my blog, [learnitmyway.com](https://learnitmyway.com/). Readers ask about the article they have open, and it answers only from that article.

<img src="docs/question-box.png" width="300" alt="The question box, as a chat about the URL shortener article. A reader asks: why didn't you use redis? The answer says that David left Redis out of the final design for two reasons, and explains them.">

Accompanying article: [Building an AI chat and evals for my blog](https://learnitmyway.com/ask-my-blog/)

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

This works like the first question in the question box. It sends the whole article to the model.

```bash
uv run ask --article https://learnitmyway.com/n8n-first-impressions/ "is it worth trying?"
```

To ask follow-up questions, add `--chat`. The command then asks for your next question after each answer.

## Options

| Option | What it does | Default |
|---|---|---|
| `--article` | The article URL | none, you must give it |
| `--chat` | Asks for a follow-up question after each answer | off |
| `--model` | Any [Pydantic AI model](https://ai.pydantic.dev/models/overview/) on Bedrock or OpenAI. OpenAI needs `OPENAI_API_KEY` | `bedrock:global.amazon.ergo-1.0` |
| `--effort` | How much the model thinks: `low` to `max` | the model's own |
| `--max-tokens` | Longest output | 8000 |
| `--articles` | The file from `load-articles` | `articles.json` |

## Evals

Each command writes a report to `results/`. Use `--note` to say what you changed, and commit before you run.

| Command | What it checks | Calls a model |
|---|---|---|
| `uv run run-questions` | Answers about one article (30 questions) | Yes |
| `uv run run-questions --questions evals/article_chats.json --judge` | Answers to follow-up questions (5 chats). The judge, a model, grades them | Yes |
| `uv run test-judge` | If the judge, a model that grades answers, agrees with the checked grades | Yes |

10 of the one-article questions are held out: do not use them to improve the prompt. Add `--held-out no` to leave them out.

## Test

```bash
BLOG_CONTENT_DIR=../learnitmyway/content/post uv run pytest
```

Without `BLOG_CONTENT_DIR`, the tests that need the real blog are skipped.

## Deploy

GitHub deploys to AWS Lambda after each merge to `main`, and once a day. See [infra/README.md](infra/README.md).
