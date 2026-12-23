# ADR 0003: Search vectors in memory with a small local model

ADR: architecture decision record. Vector: a list of numbers that represents the meaning of a text. Embedding model: the model that makes the vectors.

## Status

Accepted, 2026-12-23. This is a trial: only the search eval (`run-search`) uses vector search.

## Context

Text search ([ADR 0001](0001-search-with-sqlite-fts5.md)) misses a question that uses different words from the article. We measured vector search alone, on the same chunks ([ADR 0002](0002-chunk-articles-at-headings.md)), before we combine the two.

Measured on 2026-12-23, with 235 chunks and the 8 starter questions that have expected sections. Do not update these numbers:

| Search | Recall, best 8 | Recall, best 20 | Mean reciprocal rank | Mean words, best 8 |
|---|--:|--:|--:|--:|
| Text | 44% | 62% | 0.48 | 980 |
| Vector | 81% | 100% | 0.61 | 1,447 |

## Decision

- Keep the vectors in a NumPy array and compare the question with every chunk. Use no vector database: one comparison takes about 0.02 ms.
- Make the vectors with `jinaai/jina-embeddings-v2-small-en`, which runs locally through FastEmbed.

## Options considered

A vector database (sqlite-vec, LanceDB, pgvector) adds a dependency or a server, and gives no gain for 235 chunks.

Embedding models:

| Model | Reads whole chunks | Recall, best 8 | Mean reciprocal rank |
|---|---|--:|--:|
| jina-embeddings-v2-small-en | Yes | 81% | 0.61 |
| nomic-embed-text-v1.5-Q | Yes | 56% | 0.42 |
| granite-embedding-small-english-r2 | Yes | 44% | 0.31 |
| bge-small-en-v1.5 | No | 75% | 0.61 |
| bge-base-en-v1.5 | No | 62% | 0.60 |
| potion-retrieval-32M | No | 56% | 0.31 |
| snowflake-arctic-embed-s | No | 50% | 0.46 |
| all-MiniLM-L6-v2 | No | 38% | 0.33 |

The "No" models read 512 tokens or fewer. That ignores about 20% of our text, and FastEmbed gives no warning.

Two other tests did not help:

- Split long chunks for bge-small-en-v1.5: recall for the best 8 fell to 69%.
- Add the article title and headings to each chunk, as ADR 0002 suggests: recall for the best 8 fell to 75%.

## Consequences

- We chose the best of eight models with only 8 questions. Part of the gain can be luck.
- Vector search always finds chunks, also for a question that the blog does not cover.
- The production packages use 287 MB, more than the [250 MB limit](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html) for an AWS Lambda zip file. Lambda would need a container image.

## Revisit when

- We have new questions that we did not use to choose the model.
- There are more than about 100,000 chunks. Then consider a vector database.
