import json
import os
from pathlib import Path

import pytest

from ask_my_blog.articles import load_articles, parse_article, summary_markdown

ARTICLE = """---
title: Why I changed careers
type: post
date: 2016-08-10T06:48:00+00:00
url: /2016/08/10/why-i-changed-careers
excerpt:
    The number one question I got asked
    in interviews.
---

_Intro._

<!--more-->

## A heading

{{< highlight javascript "hl_lines=3" >}}
const a = 1
{{< / highlight >}}
"""

STUB = """---
title: "Gatsby vs Hugo, a detailed comparison"
type: post
date: 2018-07-28
excerpt: "I compare two static site generators."
existingUrl: https://medium.freecodecamp.org/gatsby-vs-hugo
url: /gatsby-vs-hugo
---
This article has been moved to [Medium](https://medium.freecodecamp.org/gatsby-vs-hugo).
"""


def test_parse_article_reads_front_matter():
    article = parse_article(ARTICLE)
    assert article.title == "Why I changed careers"
    assert article.date == "2016-08-10"
    assert article.url == "https://learnitmyway.com/2016/08/10/why-i-changed-careers/"
    assert article.excerpt == "The number one question I got asked in interviews."
    assert article.external_url is None


def test_parse_article_cleans_body():
    body = parse_article(ARTICLE).body
    assert "---" not in body
    assert "<!--more-->" not in body
    assert "## A heading" in body
    assert "```javascript\nconst a = 1\n```" in body
    assert "{{" not in body


def test_parse_article_keeps_stub_with_external_url():
    article = parse_article(STUB)
    assert article.date == "2018-07-28"
    assert article.external_url == "https://medium.freecodecamp.org/gatsby-vs-hugo"
    assert "moved to [Medium]" in article.body


def test_parse_article_rejects_unknown_shortcode():
    text = ARTICLE.replace("## A heading", '{{< youtube "abc" >}}')
    with pytest.raises(ValueError, match="unknown shortcode"):
        parse_article(text)


def test_parse_article_rejects_missing_url():
    text = ARTICLE.replace("url: /2016/08/10/why-i-changed-careers\n", "")
    with pytest.raises(ValueError, match="no url"):
        parse_article(text)


def test_parse_article_rejects_missing_front_matter():
    with pytest.raises(ValueError, match="no front matter"):
        parse_article("# Just a heading\n")


def test_load_articles_sorts_by_date(tmp_path):
    (tmp_path / "2016").mkdir()
    (tmp_path / "2016" / "a.md").write_text(ARTICLE)
    (tmp_path / "b.md").write_text(STUB)
    articles = load_articles(tmp_path)
    assert [a.date for a in articles] == ["2016-08-10", "2018-07-28"]


def test_load_articles_rejects_empty_dir(tmp_path):
    with pytest.raises(ValueError, match="no Markdown files"):
        load_articles(tmp_path)


def test_summary_markdown_lists_articles():
    articles = [parse_article(ARTICLE), parse_article(STUB.replace("Gatsby vs Hugo", "A | B"))]
    summary = summary_markdown(articles, "abc123")
    assert "2 articles" in summary
    assert "commit `abc123`" in summary
    assert "| 2016-08-10 | [Why I changed careers](https://learnitmyway.com/2016/08/10/why-i-changed-careers/) |" in summary
    assert "A \\| B" in summary
    assert summary.rstrip().endswith("| yes |")


BLOG_CONTENT = os.environ.get("BLOG_CONTENT_DIR")


@pytest.mark.skipif(
    not BLOG_CONTENT and not os.environ.get("CI"),
    reason="BLOG_CONTENT_DIR is not set",
)
def test_load_articles_reads_real_blog():
    assert BLOG_CONTENT, "BLOG_CONTENT_DIR must be set in CI"
    articles = load_articles(Path(BLOG_CONTENT))
    assert len(articles) >= 36
    assert len({a.url for a in articles}) == len(articles)
    assert all(a.title and a.body.strip() for a in articles)
    json.dumps([a.__dict__ for a in articles])
