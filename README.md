# Ask my blog

A question box for [learnitmyway.com](https://learnitmyway.com/) that answers from the blog articles.

## Load the articles

The loader reads the Markdown files in `content/post` of a [learnitmyway](https://github.com/curiousdirection/learnitmyway) checkout. It removes the front matter and keeps the title, date, URL, excerpt and body of each article. It writes them to `articles.json` with the learnitmyway commit they came from.

```bash
git clone https://github.com/curiousdirection/learnitmyway ../learnitmyway
uv sync
uv run load-articles ../learnitmyway/content/post
```

## Test

```bash
BLOG_CONTENT_DIR=../learnitmyway/content/post uv run pytest
```

Without `BLOG_CONTENT_DIR`, the test against the real blog is skipped.

## CI

The CI workflow checks out learnitmyway into `blog/`, runs the tests, and uploads `articles.json` as a build artifact. Start it by hand with a `blog_ref` to load a different branch, tag or commit.
