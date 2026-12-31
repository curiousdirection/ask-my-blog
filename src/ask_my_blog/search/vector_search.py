"""Search the chunks by meaning: compare the vector of the question with the vector of each chunk.

`VectorSearch` has the same `search(question, top)` as `KnowledgeBase`, so the search eval can
measure both. See docs/decisions/0003-search-vectors-in-memory.md.
"""

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ask_my_blog.articles import Article
from ask_my_blog.search.knowledge_base import Chunk, chunk_article

# Reads up to 8,192 tokens. Many small models read only 512 and ignore the rest of a chunk without a warning.
MODEL = "jinaai/jina-embeddings-v2-small-en"

# Makes one row for each text. Each row has length 1, so a dot product gives the cosine similarity.
Embed = Callable[[list[str]], np.ndarray]


def load_model() -> Embed:
    """The local embedding model. The first call downloads it."""
    from fastembed import TextEmbedding  # here, because tests and text search do not need it

    # Save the model in the home directory, not in FastEmbed's default, the temporary directory.
    # The system can clear that one, and then the model downloads again.
    cache = os.environ.get("FASTEMBED_CACHE_PATH") or str(Path.home() / ".cache" / "fastembed")
    model = TextEmbedding(MODEL, cache_dir=cache)
    # Use batches of 4, not FastEmbed's default of 256. Padding makes every text in a batch as long
    # as the longest one, so one long chunk in a large batch wastes a lot of work.
    return lambda texts: np.array(list(model.embed(texts, batch_size=4)))


class VectorSearch:
    def __init__(self, articles: list[Article], embed: Embed | None = None) -> None:
        self._embed = embed or load_model()
        self._chunks = [chunk for article in articles for chunk in chunk_article(article)]
        self._vectors = self._embed([chunk.text for chunk in self._chunks])

    def search(self, question: str, top: int) -> list[Chunk]:
        """The chunks with the closest meaning, best first. Unlike text search, it always finds some."""
        [question_vector] = self._embed([question])
        similarities = self._vectors @ question_vector
        best_first = np.argsort(-similarities, kind="stable")
        return [self._chunks[i] for i in best_first[:top]]
