# ADR 0001: Search the articles with SQLite FTS5

ADR: architecture decision record.

## Status

Accepted, 2026-12-22.

## Context

- A question box for learnitmyway.com answers from 36 public blog articles. The articles change only when the owner publishes.
- Version 1 sends all articles (about 36,000 tokens) with each question.
- The new version splits articles at headings into 224 chunks ([ADR 0002](0002-chunk-articles-at-headings.md)) and sends only the best 8 chunks.
- The planned host is Amazon Web Services (AWS) Lambda.

## Decision

- Use SQLite FTS5 (Full-Text Search 5), in memory.
- Build the index from `articles.json` when the process starts.
- Use porter stemming and the standard BM25 (Best Matching 25) ranking. BM25 gives rare words more weight.

## Options considered

| Option | Good | Bad |
|---|---|---|
| SQLite FTS5 | No server, no new dependency | Text search only |
| bm25s | Runs in the process, BM25 | Extra dependencies, separate stemming package |
| Tantivy | Runs in the process, strong features such as fuzzy matching | We do not need these features yet |
| LanceDB | Text, vector and hybrid (text plus vector) search without a server | Larger package. We do not need vectors yet |
| PostgreSQL with pgvector | Mature, text and vector search, could also store reader feedback | A server to pay for, secure and connect to Lambda. The built-in ranking ignores how rare a word is across articles |
| OpenSearch or Elasticsearch | Full search platform | High cost and much to operate for 36 articles |
| Amazon Bedrock Knowledge Bases | AWS manages splitting, indexing and search | Cost, tied to AWS, less control |

## Consequences

- Each Lambda instance builds its own index.
- FTS5 on Lambda is **not confirmed**. Fallback: a container image that has FTS5.
- Text search can miss a question that uses different words from the article. 10 questions are too few to measure this.
- Reader feedback needs a separate store that accepts writes.

## Revisit when

- Failure analysis shows misses because of different wording. Then consider hybrid search.
- There are many thousands of chunks, or the chunks change constantly.
- Several services must search the same data (example: normal search).
- PostgreSQL already runs for a different purpose.
