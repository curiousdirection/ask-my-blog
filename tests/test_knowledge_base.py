from ask_my_blog.articles import Article
from ask_my_blog.knowledge_base import KnowledgeBase, chunk_article


def article(body, url="https://learnitmyway.com/post/", title="Post"):
    return Article(title=title, date="2020-01-01", url=url, excerpt="", external_url=None, body=body)


def paths(body):
    return [c.heading_path for c in chunk_article(article(body))]


def test_chunk_builds_the_heading_path():
    body = "Intro.\n\n# A\n\none\n\n### B ###\n\ntwo\n\n## C\n\nthree\n\n# D\n\nfour\n"
    assert paths(body) == ["", "A", "A > B", "A > C", "D"]
    chunks = chunk_article(article(body))
    assert chunks[2].text == "### B ###\n\ntwo\n\n"
    assert "".join(c.text for c in chunks) == body


def test_chunk_ignores_hash_lines_in_code_fences():
    body = "## Shell\n\n```bash\n# a comment\n## another\n```\n\nafter\n"
    chunks = chunk_article(article(body))
    assert [c.heading_path for c in chunks] == ["Shell"]
    assert chunks[0].text == body


def test_chunk_keeps_an_article_without_headings_whole():
    body = "Just text.\n\n#hashtag is not a heading.\n"
    assert [(c.heading_path, c.text) for c in chunk_article(article(body))] == [("", body)]


def test_chunk_drops_a_heading_with_only_subheadings():
    assert paths("\n# A\n\n## B\n\ntext\n") == ["A > B"]


def test_chunk_keeps_a_heading_without_text_or_subheadings():
    assert paths("# A\n\n## [Link 1](x)\n\n## [Link 2](y)\n\n# B\n") == ["A > [Link 1](x)", "A > [Link 2](y)", "B"]


def test_search_finds_words_that_are_only_in_the_url():
    stub = article("Moved.\n", url="https://learnitmyway.com/2017/04/02/how-to-prepare-for-an-interview/")
    knowledge_base = KnowledgeBase([article("Something else.\n"), stub])
    assert [c.article for c in knowledge_base.search("preparing for interviews", 8)] == [stub]
    assert knowledge_base.search("2017", 8) == []


def test_search_accepts_query_syntax_characters():
    knowledge_base = KnowledgeBase([article("I write C++ and foo.\n")])
    for question in ['"C++ AND (foo* OR"', "NOT title: ^foo -bar NEAR( ___", 'a "b']:
        knowledge_base.search(question, 8)
    assert len(knowledge_base.search('"C++ AND (foo* OR"', 8)) == 1


def test_search_returns_nothing_for_a_question_without_words():
    knowledge_base = KnowledgeBase([article("Text.\n")])
    assert knowledge_base.search("", 8) == []
    assert knowledge_base.search("?! *() \"", 8) == []


def test_search_returns_at_most_top_chunks():
    knowledge_base = KnowledgeBase([article("# A\n\ncache\n\n# B\n\ncache\n")])
    assert [c.heading_path for c in knowledge_base.search("cache", 1)] == ["A"]
