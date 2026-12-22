# ADR 0001: Search the articles with SQLite FTS5

ADR: architecture decision record.

## Status

Accepted, 2026-12-22.

## Context

- A question box for learnitmyway.com answers from 36 public blog articles. The articles change only when the owner publishes.
- Version 1 sends all articles (about 36,000 tokens) with each question.
- The new version splits articles at headings (223 parts) and sends only the best 8 parts.
- The planned host is Amazon Web Services (AWS) Lambda.
- For the owner, running in production is more important than learning value.

## Decision

- Use SQLite FTS5 (Full-Text Search 5), in memory.
- Build the index from `articles.json` when the process starts.
- Use porter stemming and the standard BM25 (Best Matching 25) ranking. BM25 gives rare words more weight.
- Put search behind one small module, so that we can change the engine later.
- Keep the one-prompt version for now, for comparison.

### Evidence

Measured on 2026-12-22 on the real blog, in a Linux cloud container. Search only, no model.

- The top 8 parts contain every expected article for all 9 starter questions that have one.
- Each question gets about 1,400 tokens of article text on average, and 2,500 at most (estimate: characters / 4).
- The index build takes about 4 ms. A search takes less than 1 ms.
- **Surprise:** the index must include the words of each article URL. Without them, question 4 misses two articles that moved to Medium, because only their URLs contain "prepare for an interview".
- Title weights and a limit on parts per article did not help. Removal of common words increased the maximum size.

## Options considered

Only SQLite was tested. The information on the other options is general knowledge, **not checked against current documentation**.

| Option | Good | Bad |
|---|---|---|
| SQLite FTS5 | No server, no new dependency | Text search only. We must confirm that the Python SQLite on Lambda includes FTS5 |
| bm25s | Runs in the process, BM25 | Extra dependencies, separate stemming package |
| Tantivy | Runs in the process, strong features such as fuzzy matching | We do not need these features yet |
| LanceDB | Text, vector and hybrid (text plus vector) search without a server | Larger package. We do not need vectors yet |
| PostgreSQL with pgvector | Mature, text and vector search, could also store reader feedback | A server to pay for, secure and connect to Lambda. The built-in ranking ignores how rare a word is across articles |
| OpenSearch or Elasticsearch | Full search platform | High cost and much to operate for 36 articles |
| Amazon Bedrock Knowledge Bases | AWS manages splitting, indexing and search | Cost, tied to AWS, less control |

## Consequences

- There is no search server to run.
- To publish, we deploy a new `articles.json`.
- Each Lambda instance builds its own index.
- FTS5 on Lambda is **not confirmed**. Fallback: a container image that has FTS5.
- Text search can miss a question that uses different words from the article. 10 questions are too few to measure this.
- Reader feedback needs a separate store that accepts writes.

## Revisit when

- Failure analysis shows misses because of different wording. Then consider hybrid search.
- There are many thousands of parts, or the parts change constantly.
- Several services must search the same data.
- PostgreSQL already runs for a different purpose.
