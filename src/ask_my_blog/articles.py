import argparse
import datetime
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

SITE_URL = "https://learnitmyway.com"

FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
HIGHLIGHT_OPEN = re.compile(r"\{\{<\s*highlight\s+(\w+)[^>]*>\}\}")
HIGHLIGHT_CLOSE = re.compile(r"\{\{<\s*/\s*highlight\s*>\}\}")
SHORTCODE = re.compile(r"\{\{[<%].*?[>%]\}\}")
MORE = re.compile(r"^\s*<!--more-->\s*$\n?", re.MULTILINE)


@dataclass(frozen=True)
class Article:
    title: str
    date: str
    url: str
    excerpt: str
    external_url: str | None
    body: str


def parse_article(text: str, source: str = "<string>") -> Article:
    match = FRONT_MATTER.match(text)
    if match is None:
        raise ValueError(f"{source}: no front matter")
    meta = yaml.safe_load(match.group(1))
    for key in ("title", "date", "url"):
        if not meta.get(key):
            raise ValueError(f"{source}: front matter has no {key}")
    return Article(
        title=str(meta["title"]).strip(),
        date=_iso_date(meta["date"], source),
        url=_absolute_url(meta["url"]),
        excerpt=" ".join(str(meta.get("excerpt") or "").split()),
        external_url=meta.get("existingUrl"),
        body=_clean_body(text[match.end():], source),
    )


def load_articles(content_dir: Path) -> list[Article]:
    files = sorted(Path(content_dir).rglob("*.md"))
    if not files:
        raise ValueError(f"{content_dir}: no Markdown files")
    articles = [parse_article(f.read_text(encoding="utf-8"), str(f)) for f in files]
    return sorted(articles, key=lambda a: (a.date, a.url))


def _iso_date(value: object, source: str) -> str:
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    try:
        return datetime.date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError as error:
        raise ValueError(f"{source}: bad date {value!r}") from error


def _absolute_url(path: str) -> str:
    return f"{SITE_URL}/{path.strip('/')}/"


def _clean_body(body: str, source: str) -> str:
    body = HIGHLIGHT_OPEN.sub(lambda m: f"```{m.group(1)}", body)
    body = HIGHLIGHT_CLOSE.sub("```", body)
    leftover = SHORTCODE.search(body)
    if leftover:
        raise ValueError(f"{source}: unknown shortcode {leftover.group(0)}")
    body = MORE.sub("", body)
    return body.strip() + "\n"


def _git_commit(path: Path) -> str | None:
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Load blog articles into a JSON file.")
    parser.add_argument("content_dir", type=Path, help="path to content/post in a learnitmyway checkout")
    parser.add_argument("--out", type=Path, default=Path("articles.json"))
    args = parser.parse_args()

    articles = load_articles(args.content_dir)
    snapshot = {
        "source_commit": _git_commit(args.content_dir),
        "articles": [asdict(a) for a in articles],
    }
    args.out.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    words = sum(len(a.body.split()) for a in articles)
    print(f"Wrote {len(articles)} articles ({words} words) to {args.out}")
