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

The code uses [Pydantic AI](https://ai.pydantic.dev/), so it is not tied to one model vendor. The default model is GPT-6 Luna on the OpenAI API. Before the first run:

1. Make an API key at [platform.openai.com](https://platform.openai.com/). Set a low monthly budget there.
2. Set the key without saving it in your shell history: `read -s OPENAI_API_KEY && export OPENAI_API_KEY`

```bash
uv run ask "Is n8n worth trying?"
```

Options: `--articles` (default `articles.json`), `--model` (default `openai:gpt-6-luna`), `--effort` (thinking effort; default: the model's own), `--max-tokens` (default 8000). `--model` takes any [Pydantic AI model string](https://ai.pydantic.dev/models/overview/), for example `bedrock:global.amazon.nova-2-lite-v1:0` on Amazon Bedrock (sign in first with `aws login` and set `AWS_PROFILE`). The OpenAI, Bedrock and Ollama providers are installed; another provider needs its Pydantic AI extra.

### Run a free local model with Ollama

A local model costs nothing and needs no API key, but its answers are weaker. Use it to build and test, not to judge answer quality.

1. Install [Ollama](https://ollama.com/).
2. Start it with a context large enough for all the articles:

   ```bash
   OLLAMA_CONTEXT_LENGTH=65536 ollama serve
   ```

3. In another terminal, download a model and ask a question:

   ```bash
   ollama pull qwen3:8b
   uv run ask --model ollama:qwen3:8b "Is n8n worth trying?"
   ```

The code uses `http://localhost:11434/v1` unless `OLLAMA_BASE_URL` is set. With all articles in one prompt, qwen3:8b did not finish one question in 5 minutes on an M1 Pro: the prompt fills about 37,000 of its 40,960 tokens. Small local models need the smaller prompts of version 2.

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

## Decisions

- which model to start with
  - no: ollama local qwen3:8b 
    - didn't finish after 5 mins 
  - no: bedrock:global.openai.gpt-6-luna 
    - denied by aws
  - gpt-6-luna 
    - works fine
    - con: secret management
