# ADR 0002: Chunk the articles at their headings

ADR: architecture decision record. Chunk: a piece of an article that the search can find on its own.

## Status

Accepted, 2026-12-23.

## Context

- The search ([ADR 0001](0001-search-with-sqlite-fts5.md)) sends the best 8 chunks to the model, not full articles.
- The articles are Markdown, and most have headings that divide them by topic.
- The search matches words. It does not use embeddings (numbers that represent the meaning of text), so no embedding model limits the chunk size now.
- A trial of hybrid search (text plus vector) is planned, after the evals: see "Improve retrieval" in the [project plan](https://claude.ai/artifact/Xr4pbFzVK8HgdvsU9yFs3t#abd9f984-4c35).

Measured on 2026-12-23, with 36 articles. Do not update these numbers:

| Measure | Value |
|---|---|
| Chunks | 224 |
| Median chunk | 54 words |
| 90% of chunks | 156 words or fewer |
| Largest chunk | 807 words |
| Chunks with fewer than 50 words | 99, of which 25 have fewer than 20 |
| Articles without headings (one chunk each) | 12, of which 6 are short notes that link to a moved article |

## Decision

- Start a new chunk at each Markdown heading, at all levels. Ignore `#` lines in code blocks.
- Keep the heading path with each chunk, for example `Interesting decisions > No Redis cache`. Search it and send it to the model.
- Do not make a chunk for a heading that has only subheadings. It stays in their heading paths.
- Make a chunk for a heading with no text and no subheadings. The heading can be the content, for example a link.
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
- Very short chunks can use some of the 8 places and give little information.
- We did not compare the options with a test. The choice comes from the article structure and the sizes above.

## Revisit when

- Failure analysis shows that the search found the correct article but the wrong chunk, or that a chunk had too little context. Then try to send the full article, or the chunks next to the match.
- New articles have long sections or no headings.
- We start the hybrid search trial. It uses vectors (lists of numbers that represent the meaning of a text), so chunk size becomes more important:
  - **Long chunks:** an embedding model has a maximum input length. Make sure that our largest chunk fits (about 1,700 tokens, estimated at 4 characters per token).
  - **Short chunks:** a chunk such as "No server." does not say what has no server, so its vector is not very useful. Test two fixes:
    - Add the title and headings to the text before we make the vector, for example "Databases > SQLite: No server."
    - Join a short chunk with the chunk next to it.
  - Use the evals to compare these fixes and a few chunk sizes.
