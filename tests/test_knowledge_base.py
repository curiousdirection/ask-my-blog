from textwrap import dedent

from ask_my_blog.articles import Article
from ask_my_blog.knowledge_base import KnowledgeBase, chunk_article


def article(body, url="https://learnitmyway.com/post/", title="Post"):
    """An article with this body. The body can be indented like the code around it."""
    return Article(title=title, date="2020-01-01", url=url, excerpt="", external_url=None, body=dedent(body))


def heading_paths(chunks):
    return [chunk.heading_path for chunk in chunks]


def test_chunk_has_the_path_of_headings_above_it():
    chunks = chunk_article(article("""\
        Text before the first heading.

        # Databases

        We compared two.

        ### SQLite

        No server.

        ## PostgreSQL

        Needs a server.

        # Hosting

        AWS Lambda.
        """))

    assert heading_paths(chunks) == [
        "",
        "Databases",
        "Databases > SQLite",
        "Databases > PostgreSQL",
        "Hosting",
    ]


def test_chunk_text_has_its_heading_line_and_no_text_is_lost():
    post = article("""\
        Intro.

        ## SQLite ##

        No server.
        """)

    intro, sqlite = chunk_article(post)

    assert sqlite.heading_path == "SQLite"
    assert sqlite.text == "## SQLite ##\n\nNo server.\n"
    assert intro.text + sqlite.text == post.body


def test_comments_in_code_blocks_are_not_headings():
    # In Bash and Python, a line that starts with "#" is a comment. It must not split the code block.
    post = article("""\
        ## Install

        ```bash
        # Get the dependencies
        uv sync
        ## Run the tests
        uv run pytest
        ```

        Then open the app.
        """)

    chunks = chunk_article(post)

    assert heading_paths(chunks) == ["Install"]
    assert chunks[0].text == post.body


def test_article_without_headings_is_one_chunk():
    post = article("""\
        Just text.

        #hashtag is not a heading.
        """)

    chunks = chunk_article(post)

    assert heading_paths(chunks) == [""]
    assert chunks[0].text == post.body


def test_heading_with_only_subheadings_is_not_a_chunk():
    chunks = chunk_article(article("""\
        # Mockups

        ## Mobile

        One column.
        """))

    assert heading_paths(chunks) == ["Mockups > Mobile"]


def test_heading_without_text_or_subheadings_is_a_chunk():
    # The heading can be the content, for example a link.
    chunks = chunk_article(article("""\
        # Resources

        ## [Ruby Weekly](https://rubyweekly.com/)

        ## [Learn Ruby](https://example.com/)

        # The end
        """))

    assert heading_paths(chunks) == [
        "Resources > [Ruby Weekly](https://rubyweekly.com/)",
        "Resources > [Learn Ruby](https://example.com/)",
        "The end",
    ]


def test_search_finds_words_that_are_only_in_the_url():
    interview = article("Moved.", url="https://learnitmyway.com/2017/04/02/how-to-prepare-for-an-interview/")
    other = article("Something else.")
    knowledge_base = KnowledgeBase([other, interview])

    chunks = knowledge_base.search("preparing for interviews", top=8)

    assert [chunk.article for chunk in chunks] == [interview]


def test_search_ignores_the_date_in_the_url():
    knowledge_base = KnowledgeBase([article("Moved.", url="https://learnitmyway.com/2017/04/02/interview/")])

    assert knowledge_base.search("2017", top=8) == []


def test_search_accepts_query_syntax_characters():
    # FTS5 has its own query syntax. Without quotes, these questions are syntax errors.
    knowledge_base = KnowledgeBase([article("I write C++ and foo.")])

    assert len(knowledge_base.search('"C++ AND (foo* OR"', top=8)) == 1
    assert knowledge_base.search("NOT title: ^bar -baz NEAR( ___", top=8) == []


def test_search_returns_nothing_for_a_question_without_words():
    knowledge_base = KnowledgeBase([article("Text.")])

    assert knowledge_base.search("", top=8) == []
    assert knowledge_base.search('?! *() "', top=8) == []


def test_search_returns_at_most_top_chunks():
    knowledge_base = KnowledgeBase([article("""\
        # Browser

        Has a cache.

        # Server

        Has a cache.
        """)])

    assert len(knowledge_base.search("cache", top=8)) == 2
    assert len(knowledge_base.search("cache", top=1)) == 1
