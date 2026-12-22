from ask_my_blog.articles import Article
from ask_my_blog.knowledge_base import KnowledgeBase, split_article


def article(body, url="https://learnitmyway.com/post/", title="Post"):
    return Article(title=title, date="2020-01-01", url=url, excerpt="", external_url=None, body=body)


def paths(body):
    return [p.heading_path for p in split_article(article(body))]


def test_split_builds_the_heading_path():
    body = "Intro.\n\n# A\n\none\n\n### B ###\n\ntwo\n\n## C\n\nthree\n\n# D\n\nfour\n"
    assert paths(body) == ["", "A", "A > B", "A > C", "D"]
    parts = split_article(article(body))
    assert parts[2].text == "### B ###\n\ntwo\n\n"
    assert "".join(p.text for p in parts) == body


def test_split_ignores_hash_lines_in_code_fences():
    body = "## Shell\n\n```bash\n# a comment\n## another\n```\n\nafter\n"
    parts = split_article(article(body))
    assert [p.heading_path for p in parts] == ["Shell"]
    assert parts[0].text == body


def test_split_keeps_an_article_without_headings_whole():
    body = "Just text.\n\n#hashtag is not a heading.\n"
    assert [(p.heading_path, p.text) for p in split_article(article(body))] == [("", body)]


def test_split_drops_parts_with_only_a_heading():
    assert paths("\n# A\n\n## B\n\ntext\n\n## Empty\n") == ["A > B"]


def test_search_finds_words_that_are_only_in_the_url():
    stub = article("Moved.\n", url="https://learnitmyway.com/2017/04/02/how-to-prepare-for-an-interview/")
    knowledge_base = KnowledgeBase([article("Something else.\n"), stub])
    assert [p.article for p in knowledge_base.search("preparing for interviews", 8)] == [stub]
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


def test_search_returns_at_most_top_parts():
    knowledge_base = KnowledgeBase([article("# A\n\ncache\n\n# B\n\ncache\n")])
    assert [p.heading_path for p in knowledge_base.search("cache", 1)] == ["A"]
