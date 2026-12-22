"""Split the articles at their headings and search the parts with SQLite full-text search (FTS5).

Callers use only `KnowledgeBase(articles).search(question, top)` and `Part`, so the search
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
class Part:
    article: Article
    heading_path: str  # for example "Interesting decisions > No Redis cache"; "" before the first heading
    text: str  # includes the part's own heading line


def split_article(article: Article) -> list[Part]:
    """One part per heading, without the parts that have a heading and nothing else."""
    parts: list[Part] = []
    headings: list[tuple[int, str]] = []  # (level, title) of the current heading and those above it
    lines: list[str] = []
    fence = None

    def end_part() -> None:
        content = lines[1:] if headings else lines
        if "".join(content).strip():
            path = " > ".join(title for _, title in headings)
            parts.append(Part(article, path, "".join(lines)))

    for line in article.body.splitlines(keepends=True):
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = None
        elif marker:
            fence = marker[1]
        elif heading := HEADING.match(line.rstrip()):
            end_part()
            level = len(heading[1])
            title = CLOSING_HASHES.sub("", heading[2]).strip()
            headings = [h for h in headings if h[0] < level] + [(level, title)]
            lines = []
        lines.append(line)
    end_part()
    return parts


def _url_words(url: str) -> str:
    return re.sub(r"[\W\d_]+", " ", urlsplit(url).path).strip()


class KnowledgeBase:
    def __init__(self, articles: list[Article]) -> None:
        self._parts = [part for article in articles for part in split_article(article)]
        self._db = sqlite3.connect(":memory:")
        # The URL words must be indexed: some articles that moved to another site have
        # words such as "prepare for an interview" only in their URL.
        self._db.execute(
            "CREATE VIRTUAL TABLE parts USING fts5("
            "title, heading_path, url_words, body, tokenize='porter unicode61')"
        )
        self._db.executemany(
            "INSERT INTO parts (rowid, title, heading_path, url_words, body) VALUES (?, ?, ?, ?, ?)",
            [
                (i, p.article.title, p.heading_path, _url_words(p.article.url), p.text)
                for i, p in enumerate(self._parts)
            ],
        )

    def search(self, question: str, top: int) -> list[Part]:
        """The parts that match the question best, best first."""
        # Each word is quoted, so FTS5 query syntax in a question has no effect.
        query = " OR ".join(f'"{word}"' for word in re.findall(r"\w+", question))
        if not query:
            return []
        rows = self._db.execute(
            "SELECT rowid FROM parts WHERE parts MATCH ? ORDER BY rank, rowid LIMIT ?", (query, top)
        )
        return [self._parts[rowid] for (rowid,) in rows]
