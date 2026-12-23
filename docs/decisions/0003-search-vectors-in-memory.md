# ADR 0003: Search vectors in memory with a small local model

ADR: architecture decision record. Vector: a list of numbers that represents the meaning of a text. Embedding model: the model that makes the vectors.

## Status

Accepted, 2026-12-23, for measurement only. The question box does not use vector search yet: it still finds chunks with text search ([ADR 0001](0001-search-with-sqlite-fts5.md)).

## Context

- The question box answers a reader's question in two steps: a search finds the best chunks (pieces of articles), then a language model writes the answer from them. This ADR is about the search step.
- The command `run-search` measures the search step alone. It checks if the search finds the article sections that should answer each test question.
- Text search misses a question that uses different words from the article.
- We measure vector search alone first. Then we can see what it adds before we combine it with text search (hybrid search).
- The chunks are the same as for text search ([ADR 0002](0002-chunk-articles-at-headings.md)).

Measured on 2026-12-23, with 36 articles (235 chunks) and the 8 starter questions that have expected sections. Do not update these numbers:

| Search | Recall, best 8 | Recall, best 12 | Recall, best 20 | Mean reciprocal rank |
|---|--:|--:|--:|--:|
| Text | 44% | 44% | 62% | 0.48 |
| Vector | 81% | 94% | 100% | 0.61 |

8 questions are few: one question changes recall by up to 12 points. This shows a direction, not a proof.

## Decision

- Keep the vectors in a NumPy array in memory. Compare the question with every chunk. Use no vector database.
- Make the vectors with `jinaai/jina-embeddings-v2-small-en`, which runs locally through FastEmbed. It reads up to 8,192 tokens, so it reads every chunk to its end. The largest chunk has 2,154 tokens.
- Make each vector from the chunk text, which includes its own heading but not the article title.

## Options considered

Where to keep the vectors:

| Option | Good | Bad |
|---|---|---|
| NumPy array | A few lines of code. Always finds the closest vectors. All vectors use 0.5 MB, and one comparison takes about 0.02 ms | Compares every chunk, so it slows down as chunks increase |
| sqlite-vec | Uses the SQLite that we have | An extension to install on AWS Lambda. No gain at this size |
| LanceDB, or PostgreSQL with pgvector | Good for many vectors | See ADR 0001. No gain at this size |

Which embedding model. All rows use the chunk text only, and the instruction for questions if the model has one:

| Option | Reads whole chunks | Recall, best 8 | Recall, best 20 | Mean reciprocal rank |
|---|---|--:|--:|--:|
| jina-embeddings-v2-small-en (125 MB) | Yes | 81% | 100% | 0.61 |
| nomic-embed-text-v1.5-Q | Yes | 56% | 75% | 0.42 |
| granite-embedding-small-english-r2 | Yes | 44% | 75% | 0.31 |
| bge-small-en-v1.5 (65 MB) | No | 75% | 81% | 0.61 |
| bge-base-en-v1.5 | No | 62% | 81% | 0.60 |
| potion-retrieval-32M | No | 56% | 56% | 0.31 |
| snowflake-arctic-embed-s | No | 50% | 88% | 0.46 |
| all-MiniLM-L6-v2 | No | 38% | 50% | 0.33 |
| A model on Amazon Bedrock or the OpenAI API | Not checked | Not measured | Not measured | Not measured |

"No" means that the model reads only the first 512 tokens of a chunk, or 256 for all-MiniLM-L6-v2. A limit of 512 tokens cuts 14 of our 235 chunks and ignores about 20% of all the text. FastEmbed gives no warning. We do not accept this, so we use a model that reads whole chunks.

We also tried to keep bge-small-en-v1.5 and split its long chunks. This needs more code, and recall for the best 8 fell to 69%.

ADR 0002 suggests a test: add the article title and heading path to each chunk before we make its vector. It did not help: recall for the best 8 fell from 81% to 75%, and the mean reciprocal rank fell from 0.61 to 0.55. So we use the chunk text only.

## Consequences

- We tested eight models on these 8 questions and chose the one with the best score. Part of that score can be luck, so expect a smaller gain on new questions.
- Vector search finds longer chunks, so the best 8 chunks have more words than with text search: 1,447 and 980 on average. If the question box uses it, each question sends more text to the language model.
- Vector search always returns chunks, also for "write me a poem about cats". Text search can find nothing, and then the question box answers "The blog does not cover this" without a call to the language model. With vector search, this never happens.
- FastEmbed and its dependencies are large: all production packages use 287 MB. This is more than the [250 MB limit](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html) for an AWS Lambda zip file, so Lambda needs a container image if the question box uses vector search.
- `run-search` makes all chunk vectors again in each run, which takes about 15 seconds. In production, make them when an article is published and save them in a file.
- A different embedding model needs new vectors for all chunks.

## Revisit when

- We combine vector search with text search, or the question box uses vector search.
- We have more questions. Then compare the models again.
- There are more than about 100,000 chunks, or several services must search the same vectors. Then consider a vector database.
