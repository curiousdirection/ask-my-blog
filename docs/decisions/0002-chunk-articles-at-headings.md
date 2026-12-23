# ADR 0002: Chunk the articles at their headings

ADR: architecture decision record. Chunk: a piece of an article that the search can find on its own.

## Status

Accepted, 2026-12-23.

## Context

- The search ([ADR 0001](0001-search-with-sqlite-fts5.md)) sends the best 8 chunks to the model, not full articles.
- The articles are Markdown, and most have headings that divide them by topic.
- The search matches words. It does not use embeddings (numbers that represent the meaning of text), so no embedding model limits the chunk size now.
- A trial of hybrid search (text plus vector) is planned, after the evals: see "Improve retrieval" in the [project plan](https://claude.ai/artifact/Xr4pbFzVK8HgdvsU9yFs3t#abd9f984-4c35).

Measured on the 36 articles, 2026-12-23:

| Measure | Value |
|---|---|
| Chunks | 223 |
| Median chunk | 54 words |
| 90% of chunks | 156 words or fewer |
| Largest chunk | 807 words |
| Chunks with fewer than 50 words | 98, of which 24 have fewer than 20 |
| Articles without headings (one chunk each) | 12, of which 6 are short notes that link to a moved article |

## Decision

- Start a new chunk at each Markdown heading, at all levels. Ignore `#` lines in code blocks.
- Keep the heading path with each chunk, for example `Interesting decisions > No Redis cache`. Search it and send it to the model.
- Do not make a chunk for a heading that has no text directly below it (12 headings). If it has subheadings, it stays in their heading paths.
- Set no size limit and no overlap.

## Options considered

| Option | Good | Bad |
|---|---|---|
| At headings | Uses the author's own topics. Simple, same result each time, no new dependency | Chunk sizes vary |
| Full articles | No lost context | Sends more unrelated text. A match does not show where the answer is |
| Fixed size with overlap | Even sizes, works without headings | Can cut an idea or a code block. Overlap repeats text |
| At headings, then split large chunks | Limits the largest chunks | More code, for only 6 chunks of more than 500 words |
| Semantic (split where the meaning changes) | Works without headings | Usually needs an embedding model. More cost, harder to test |
| A model writes context for each chunk | Chunks make sense alone | A model call for each chunk when articles change |

## Consequences

- A chunk can lose context from the rest of its article. The title and heading path help, but do not replace it.
- An answer that needs many sections of one article can miss some of them.
- A heading with no text and no subheadings is lost to the search. There is one: the link "Ruby Weekly newsletter" in "Learn Ruby and Rails with these resources".
- Very short chunks can use some of the 8 places and give little information.
- We did not compare the options with a test. The choice comes from the article structure and the sizes above.

## Revisit when

- Failure analysis shows that the search found the correct article but the wrong chunk, or that a chunk had too little context. Then try to send the full article, or the chunks next to the match.
- New articles have long sections or no headings.
- We try hybrid search. Then:
  - Check the input limit of the embedding model. The largest chunk is about 1,700 tokens (estimate: 4 characters per token).
  - Compare a few chunk sizes with the evals.
  - Test two fixes for short chunks, which can give weak vectors: embed the title and heading path with the text, or merge short chunks with their neighbours.
