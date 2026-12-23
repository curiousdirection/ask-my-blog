"""Search the chunks by meaning: compare the vector of the question with the vector of each chunk.

`VectorSearch` has the same `search(question, top)` as `KnowledgeBase`, so the search eval can
measure both. See docs/decisions/0003-search-vectors-in-memory.md.
"""

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ask_my_blog.articles import Article
from ask_my_blog.knowledge_base import Chunk, chunk_article

MODEL = "BAAI/bge-small-en-v1.5"
# The model was trained with this text before each question, and none before each passage.
# FastEmbed does not add it, not even in `query_embed` (checked in 0.10.0, 2026-12-23).
# https://huggingface.co/BAAI/bge-small-en-v1.5#model-list
QUESTION_INSTRUCTION = "Represent this sentence for searching relevant passages: "

# Makes one row for each text. Each row has length 1, so a dot product gives the cosine similarity.
Embed = Callable[[list[str]], np.ndarray]


def load_model() -> Embed:
    """The local embedding model. The first call downloads it."""
    from fastembed import TextEmbedding  # here, because tests and text search do not need it

    # FastEmbed's own default is the temporary directory, which the system can clear.
    cache = os.environ.get("FASTEMBED_CACHE_PATH") or str(Path.home() / ".cache" / "fastembed")
    model = TextEmbedding(MODEL, cache_dir=cache)
    return lambda texts: np.array(list(model.embed(texts)))


class VectorSearch:
    def __init__(self, articles: list[Article], embed: Embed | None = None) -> None:
        self._embed = embed or load_model()
        self._chunks = [chunk for article in articles for chunk in chunk_article(article)]
        self._vectors = self._embed([chunk.text for chunk in self._chunks])

    def search(self, question: str, top: int) -> list[Chunk]:
        """The chunks with the closest meaning, best first. Unlike text search, it always finds some."""
        [question_vector] = self._embed([QUESTION_INSTRUCTION + question])
        similarities = self._vectors @ question_vector
        best_first = np.argsort(-similarities, kind="stable")
        return [self._chunks[i] for i in best_first[:top]]
