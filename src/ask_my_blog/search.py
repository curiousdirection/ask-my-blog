"""Version 2: split the articles into parts and find the best parts for a question.

The index is SQLite full-text search (FTS5) in memory, ranked by BM25. It is built
into Python, so it needs no server and no extra dependency.
"""

import re
import sqlite3
from dataclasses import dataclass

from ask_my_blog.articles import Article

# Parts start at these heading levels. Deeper headings stay inside their part.
SPLIT_LEVELS = (2, 3)
# A part longer than this is split again at paragraph breaks.
MAX_WORDS = 400
DEFAULT_TOP = 8

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
WORD = re.compile(r"[a-z0-9]+")
# Common words that match almost every part and only add noise to the ranking.
STOP_WORDS = set(
    "a an and are as at be but by can do does for from had has have how i if in is it its "
    "me my of on or should so than that the their them then there these this to was we "
    "what when where which who why will with would you your".split()
)
# Weights of the BM25 columns: title, heading, text.
WEIGHTS = (5.0, 3.0, 1.0)


@dataclass(frozen=True)
class Part:
    article: Article
    heading: str
    text: str


def split_article(article: Article) -> list[Part]:
    """Split an article at its level 2 and 3 headings. Headings in code blocks do not count."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    path: dict[int, str] = {}
    in_code = False
    for line in article.body.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
        match = None if in_code else HEADING.match(line)
        if match and len(match.group(1)) in SPLIT_LEVELS:
            level = len(match.group(1))
            path = {lv: h for lv, h in path.items() if lv < level}
            path[level] = match.group(2)
            sections.append((" > ".join(path[lv] for lv in sorted(path)), []))
        sections[-1][1].append(line)

    parts = []
    for heading, lines in sections:
        text = "\n".join(lines).strip()
        if text:
            parts += [Part(article, heading, chunk) for chunk in _limit(text)]
    return parts or [Part(article, "", article.body.strip())]


def _limit(text: str) -> list[str]:
    """Split text at blank lines into chunks of at most MAX_WORDS words (a longer paragraph stays whole)."""
    chunks: list[str] = []
    current: list[str] = []
    words = 0
    for paragraph in re.split(r"\n\s*\n", text):
        n = len(paragraph.split())
        if current and words + n > MAX_WORDS:
            chunks.append("\n\n".join(current))
            current, words = [], 0
        current.append(paragraph)
        words += n
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def query_terms(question: str) -> list[str]:
    terms = [w for w in WORD.findall(question.lower()) if w not in STOP_WORDS]
    return list(dict.fromkeys(terms))


class SearchIndex:
    def __init__(self, articles: list[Article]):
        self.parts = [part for article in articles for part in split_article(article)]
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            "CREATE VIRTUAL TABLE parts USING fts5(title, heading, text, tokenize='porter unicode61')"
        )
        self.db.executemany(
            "INSERT INTO parts (rowid, title, heading, text) VALUES (?, ?, ?, ?)",
            [(i, _title_words(p.article), p.heading, p.text) for i, p in enumerate(self.parts)],
        )

    def search(self, question: str, top: int = DEFAULT_TOP) -> list[Part]:
        """The best parts for the question, best first. Any word of the question may match."""
        terms = query_terms(question)
        if not terms:
            return []
        query = " OR ".join(f'"{t}"' for t in terms)
        rows = self.db.execute(
            "SELECT rowid FROM parts WHERE parts MATCH ? ORDER BY bm25(parts, ?, ?, ?) LIMIT ?",
            (query, *WEIGHTS, top),
        ).fetchall()
        return [self.parts[rowid] for (rowid,) in rows]


def _title_words(article: Article) -> str:
    """The title and the words of the URL: a moved article has little text but a clear address."""
    slug = article.url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
    return f"{article.title} {slug}"
