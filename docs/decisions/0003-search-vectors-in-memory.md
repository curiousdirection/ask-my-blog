# ADR 0003: Search vectors in memory with a small local model

ADR: architecture decision record. Vector: a list of numbers that represents the meaning of a text. Embedding model: the model that makes the vectors.

## Status

Accepted, 2026-12-23. Used only in `run-search`. `ask` still uses text search ([ADR 0001](0001-search-with-sqlite-fts5.md)).

## Context

- Text search misses a question that uses different words from the article.
- We measure vector search alone first. Then we can see what it adds before we combine it with text search (hybrid search).
- The chunks are the same as for text search ([ADR 0002](0002-chunk-articles-at-headings.md)).

Measured on 2026-12-23, with 36 articles (235 chunks) and the 8 starter questions that have expected sections. Do not update these numbers:

| Search | Recall, best 8 | Recall, best 12 | Recall, best 20 | Mean reciprocal rank |
|---|--:|--:|--:|--:|
| Text | 44% | 44% | 62% | 0.48 |
| Vector | 75% | 75% | 81% | 0.61 |

8 questions are few: one question changes recall by up to 12 points. This shows a direction, not a proof.

## Decision

- Keep the vectors in a NumPy array in memory. Compare the question with every chunk. Use no vector database.
- Make the vectors with `BAAI/bge-small-en-v1.5`, which runs locally through FastEmbed.
- Make each vector from the chunk text, which includes its own heading but not the article title.

## Options considered

Where to keep the vectors:

| Option | Good | Bad |
|---|---|---|
| NumPy array | A few lines of code. Always finds the closest vectors. All vectors use 0.4 MB, and one comparison takes about 0.02 ms | Compares every chunk, so it slows down as chunks increase |
| sqlite-vec | Uses the SQLite that we have | An extension to install on AWS Lambda. No gain at this size |
| LanceDB, or PostgreSQL with pgvector | Good for many vectors | See ADR 0001. No gain at this size |

Which embedding model. All rows use the chunk text only, and the question instruction if the model has one:

| Option | Recall, best 8 | Mean reciprocal rank | Notes |
|---|--:|--:|---|
| bge-small-en-v1.5 | 75% | 0.61 | 65 MB |
| bge-base-en-v1.5 | 62% | 0.60 | About 3 times slower |
| snowflake-arctic-embed-s | 50% | 0.46 | The only one that found "who are you?" |
| potion-retrieval-32M | 56% | 0.31 | Fastest |
| all-MiniLM-L6-v2 | 38% | 0.33 | |
| A model on Amazon Bedrock or the OpenAI API | Not measured | Not measured | A network call and a login for each run |

ADR 0002 suggests a test: add the article title and heading path to each chunk before we make its vector. We tested this with bge-small-en-v1.5, and it did not help. Recall for the best 8 stayed at 75%, but the mean reciprocal rank fell from 0.61 to 0.51. So we use the chunk text only.

## Consequences

- We tested five models on these 8 questions and chose the one with the best score. Part of that score can be luck, so expect a smaller gain on new questions.
- "who are you?" still finds no expected section.
- The model reads at most 512 tokens. It ignores the end of 14 of the 235 chunks. The largest has 2,154 tokens.
- Vector search always returns chunks, also for "write me a poem about cats". If `ask` uses it, the answer "The blog does not cover this" without a model call no longer happens.
- FastEmbed and its dependencies are large: all production packages use 287 MB. This is more than the [250 MB limit](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html) for an AWS Lambda zip file, so Lambda needs a container image if `ask` uses this.
- `run-search` makes all chunk vectors again in each run, which takes a few seconds. In production, make them when an article is published and save them in a file.
- A different embedding model needs new vectors for all chunks.

## Revisit when

- We combine vector search with text search, or `ask` uses vectors.
- We have more questions. Then compare the models again.
- There are more than about 100,000 chunks, or several services must search the same vectors. Then consider a vector database.
