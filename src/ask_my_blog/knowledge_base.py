"""Split the articles at their headings and search the chunks with SQLite full-text search (FTS5).

Callers use only `KnowledgeBase(articles).search(question, top)` and `Chunk`, so the search
engine can change without changes to them.
"""

import re
import sqlite3
from dataclasses import dataclass
from urllib.parse import urlsplit

from ask_my_blog.articles import Article

HEADING = re.compile(r" {0,3}(#{1,6})(?:\s+|$)(.*)")
CLOSING_HASHES = re.compile(r"(?:^|\s+)#+$")
FENCE = re.compile(r"\s*(`{3,}|~{3,})")


@dataclass(frozen=True)
class Chunk:
    article: Article
    heading_path: str  # for example "Interesting decisions > No Redis cache"; "" before the first heading
    text: str  # includes the chunk's own heading line


def chunk_article(article: Article) -> list[Chunk]:
    """One chunk per heading, except a heading with only subheadings: their heading paths include it."""
    chunks: list[Chunk] = []
    headings: list[tuple[int, str]] = []  # (level, title) of the current heading and those above it
    lines: list[str] = []
    fence = None

    def end_chunk(next_level: int = 0) -> None:
        content = lines[1:] if headings else lines
        has_text = "".join(content).strip()
        has_subheading = headings and next_level > headings[-1][0]
        if has_text or (headings and not has_subheading):
            path = " > ".join(title for _, title in headings)
            chunks.append(Chunk(article, path, "".join(lines)))

    for line in article.body.splitlines(keepends=True):
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = None
        elif marker:
            fence = marker[1]
        elif heading := HEADING.match(line.rstrip()):
            level = len(heading[1])
            end_chunk(next_level=level)
            title = CLOSING_HASHES.sub("", heading[2]).strip()
            headings = [h for h in headings if h[0] < level] + [(level, title)]
            lines = []
        lines.append(line)
    end_chunk()
    return chunks


def _url_words(url: str) -> str:
    return re.sub(r"[\W\d_]+", " ", urlsplit(url).path).strip()


class KnowledgeBase:
    def __init__(self, articles: list[Article]) -> None:
        self._chunks = [chunk for article in articles for chunk in chunk_article(article)]
        self._db = sqlite3.connect(":memory:")
        # The URL words must be indexed: some articles that moved to another site have
        # words such as "prepare for an interview" only in their URL.
        self._db.execute(
            "CREATE VIRTUAL TABLE chunks USING fts5("
            "title, heading_path, url_words, body, tokenize='porter unicode61')"
        )
        self._db.executemany(
            "INSERT INTO chunks (rowid, title, heading_path, url_words, body) VALUES (?, ?, ?, ?, ?)",
            [
                (i, c.article.title, c.heading_path, _url_words(c.article.url), c.text)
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
