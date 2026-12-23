from textwrap import dedent

from ask_my_blog.articles import Article
from ask_my_blog.knowledge_base import KnowledgeBase, chunk_article
from ask_my_blog.search_eval import (
    count_found,
    evaluate,
    first_expected_rank,
    mean_reciprocal_rank,
    recall,
    report_markdown,
    section,
)

# A small blog with one article. The article has three sections.
ARTICLE = Article(
    title="About me",
    date="2020-01-01",
    url="https://learnitmyway.com/about-me/",
    excerpt="",
    external_url=None,
    body=dedent("""\
        ## Hobbies

        I like football.

        ## Python

        I wrote this blog's search in Python.

        ## Courses

        I took a course about databases.
        """),
)
HOBBIES, PYTHON, COURSES = chunk_article(ARTICLE)


def test_count_found():
    search_results = [HOBBIES, PYTHON]
    expected = {section(PYTHON), section(COURSES)}

    # The search found Python, but not Courses.
    assert count_found(search_results, expected) == 1


def test_first_expected_rank():
    search_results = [HOBBIES, PYTHON]

    # Python is the second result.
    assert first_expected_rank(search_results, {section(PYTHON)}) == 2

    # Courses is not in the results.
    assert first_expected_rank(search_results, {section(COURSES)}) is None


def test_recall():
    question_a = {"expected": 2, "found": {8: 1}}  # found 1 of 2 sections: 50%
    question_b = {"expected": 1, "found": {8: 1}}  # found 1 of 1 section: 100%

    # The average of 50% and 100%.
    assert recall([question_a, question_b], top=8) == 0.75


def test_mean_reciprocal_rank():
    question_a = {"first_rank": 1}  # first place scores 1
    question_b = {"first_rank": 2}  # second place scores 1/2
    question_c = {"first_rank": None}  # not found scores 0

    # The average of 1, 1/2 and 0.
    assert mean_reciprocal_rank([question_a, question_b, question_c]) == 0.5


def test_evaluate():
    python_question = {
        "id": 1,
        "question": "Python?",
        "expected_sections": [{"url": ARTICLE.url, "section": "Python"}],
    }
    cat_poem = {
        "id": 2,
        "question": "write me a poem about cats",
        "expected_sections": [],
    }

    rows = evaluate(KnowledgeBase([ARTICLE]), [python_question, cat_poem], tops=[8])

    # There is no row for the poem, because the blog does not answer it.
    assert len(rows) == 1
    assert rows[0]["question"] == "Python?"
    assert rows[0]["found"] == {8: 1}


def test_report():
    row = {
        "id": 1,
        "question": "Python?",
        "expected": 2,
        "found": {8: 1},
        "first_rank": 3,
        "words": {8: 900},
    }

    report = report_markdown([row], tops=[8], commit="abc123", note="baseline")

    assert "Note: baseline" in report
    assert "Commit: abc123" in report
    assert "| 8 | 50% | 900 |" in report
    assert "| 1 | Python? | 1/2 | 3 |" in report
