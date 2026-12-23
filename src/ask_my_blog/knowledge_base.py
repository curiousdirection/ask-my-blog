"""Split the articles at their headings and search the chunks with SQLite full-text search (FTS5).

Callers use only `KnowledgeBase(articles).search(question, top)` and `Chunk`, so the search
engine can change without changes to them.
"""

import re
import sqlite3
from dataclasses import dataclass

from ask_my_blog.articles import Article

HEADING = re.compile(r"(#{1,6})\s+(.*)")


@dataclass(frozen=True)
class Chunk:
    article: Article
    heading_path: str  # for example "Interesting decisions > No Redis cache"; "" before the first heading
    text: str  # includes the chunk's own heading line


def chunk_article(article: Article) -> list[Chunk]:
    """Start a new chunk at each heading."""
    chunks: list[Chunk] = []
    headings: list[tuple[int, str]] = []  # (level, title) of the current heading and those above it
    lines: list[str] = []
    in_code_block = False

    def end_chunk() -> None:
        if lines:
            path = " > ".join(title for _, title in headings)
            chunks.append(Chunk(article, path, "".join(lines)))

    for line in article.body.splitlines(keepends=True):
        if line.startswith("```"):
            in_code_block = not in_code_block
        heading = HEADING.match(line)
        if heading and not in_code_block:
            end_chunk()
            level = len(heading[1])
            headings = [h for h in headings if h[0] < level] + [(level, heading[2].strip())]
            lines = []
        lines.append(line)
    end_chunk()
    return chunks


class KnowledgeBase:
    def __init__(self, articles: list[Article]) -> None:
        self._chunks = [chunk for article in articles for chunk in chunk_article(article)]
        self._db = sqlite3.connect(":memory:")
        # The URL must be indexed: some articles that moved to another site have
        # words such as "prepare for an interview" only in their URL.
        self._db.execute(
            "CREATE VIRTUAL TABLE chunks USING fts5("
            "title, heading_path, url, body, tokenize='porter unicode61')"
        )
        self._db.executemany(
            "INSERT INTO chunks (rowid, title, heading_path, url, body) VALUES (?, ?, ?, ?, ?)",
            [
                (i, c.article.title, c.heading_path, c.article.url, c.text)
                for i, c in enumerate(self._chunks)
            ],
        )

    def search(self, question: str, top: int) -> list[Chunk]:
        """The chunks that match the question best, best first."""
        # Each word is quoted, so FTS5 query syntax in a question has no effect.
        query = " OR ".join(f'"{word}"' for word in re.findall(r"\w+", question))
        if not query:
            return []
        rows = self._db.execute(
            "SELECT rowid FROM chunks WHERE chunks MATCH ? ORDER BY rank, rowid LIMIT ?", (query, top)
        )
        return [self._chunks[rowid] for (rowid,) in rows]
