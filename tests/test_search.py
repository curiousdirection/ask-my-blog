from test_answer import ARTICLES, CAREERS, GATSBY, fake_agent

from ask_my_blog.answer import SEARCH_INSTRUCTIONS, ask
from ask_my_blog.articles import Article
from ask_my_blog.search import MAX_WORDS, SearchIndex, query_terms, split_article


def article(body, title="Title", url="https://learnitmyway.com/a-post/"):
    return Article(title=title, date="2020-01-01", url=url, excerpt="", external_url=None, body=body)


def test_split_article_at_level_2_and_3_headings_with_their_path():
    body = "Intro.\n\n## Setup\n\nInstall it.\n\n### On a Mac\n\nUse brew.\n\n#### Detail\n\nStays.\n\n## Use\n\nRun it.\n"
    parts = split_article(article(body))
    assert [p.heading for p in parts] == ["", "Setup", "Setup > On a Mac", "Use"]
    assert parts[2].text == "### On a Mac\n\nUse brew.\n\n#### Detail\n\nStays."


def test_split_article_ignores_headings_in_code_blocks():
    body = "## Script\n\n```bash\n## not a heading\necho hi\n```\n"
    parts = split_article(article(body))
    assert [p.heading for p in parts] == ["Script"]


def test_split_article_splits_long_parts_at_paragraphs():
    paragraph = " ".join(["word"] * (MAX_WORDS // 2 + 10))
    parts = split_article(article("## Long\n\n" + "\n\n".join([paragraph] * 3)))
    assert len(parts) == 3
    assert all(p.heading == "Long" for p in parts)


def test_split_article_keeps_a_short_moved_note():
    assert [p.text for p in split_article(GATSBY)] == ["This article has been moved to Medium."]


def test_query_terms_drop_common_words_and_repeats():
    assert query_terms("Should I use Gatsby or Hugo? Gatsby!") == ["use", "gatsby", "hugo"]


def test_search_ranks_the_matching_article_first():
    index = SearchIndex(ARTICLES)
    assert index.search("Why did the thesis matter?")[0].article == CAREERS


def test_search_matches_title_and_url_words_of_a_moved_note():
    moved = article("Moved to Medium.", title="Ensure it is the right job for you",
                    url="https://learnitmyway.com/how-to-prepare-for-an-interview/")
    index = SearchIndex([CAREERS, moved])
    assert [p.article for p in index.search("How do I prepare for an interview?")] == [moved]


def test_search_stems_words():
    index = SearchIndex([article("I was changing careers.")])
    assert index.search("Why did you change career?")


def test_search_with_only_common_words_finds_nothing():
    assert SearchIndex(ARTICLES).search("Why is it?") == []


def test_ask_with_an_index_sends_only_the_parts_with_the_question():
    seen = []
    agent = fake_agent({"answer": "Because of my thesis.", "sources": [CAREERS.url]}, seen=seen)
    answer = ask(agent, ARTICLES, "Why the thesis?", SearchIndex(ARTICLES), top=1)
    messages, _ = seen[0]
    assert messages[0].instructions == SEARCH_INSTRUCTIONS
    prompt = messages[0].parts[-1].content
    assert f'url="{CAREERS.url}"' in prompt
    assert "I liked the algorithm in my thesis." in prompt
    assert GATSBY.url not in prompt
    assert prompt.endswith("Question: Why the thesis?")
    assert answer.retrieved == [CAREERS]
