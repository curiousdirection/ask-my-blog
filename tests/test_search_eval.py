from ask_my_blog.articles import Article
from ask_my_blog.knowledge_base import Chunk
from ask_my_blog.search_eval import evaluate, mean_reciprocal_rank, recall, report_markdown

ARTICLE = Article(
    title="Post",
    date="2020-01-01",
    url="https://learnitmyway.com/post/",
    excerpt="",
    external_url=None,
    body="",
)


class FakeSearch:
    """Always returns the same sections, best first, so a test shows what the search found."""

    def __init__(self, sections):
        self.chunks = [Chunk(ARTICLE, section, "some text") for section in sections]

    def search(self, question, top):
        return self.chunks[:top]


def make_question(text, expected_sections):
    return {
        "id": 1,
        "question": text,
        "expected_sections": [
            {"url": ARTICLE.url, "section": section} for section in expected_sections
        ],
    }


def test_counts_how_many_expected_sections_the_search_found():
    question = make_question(
        "what have you built?",
        expected_sections=["URL shortener", "Job digest"],
    )
    search = FakeSearch(["My hobbies", "URL shortener"])

    rows = evaluate(search, [question], tops=[1, 2])

    found = rows[0]["found"]
    assert found[1] == 0  # the best result is "My hobbies", which does not answer the question
    assert found[2] == 1  # the best 2 results include "URL shortener", but not "Job digest"


def test_first_rank_is_the_position_of_the_first_expected_section():
    question = make_question("what have you built?", expected_sections=["URL shortener"])
    search = FakeSearch(["My hobbies", "URL shortener"])

    rows = evaluate(search, [question], tops=[2])

    assert rows[0]["first_rank"] == 2


def test_first_rank_is_none_when_no_expected_section_is_found():
    question = make_question("what have you built?", expected_sections=["URL shortener"])
    search = FakeSearch(["My hobbies"])

    rows = evaluate(search, [question], tops=[2])

    assert rows[0]["first_rank"] is None


def test_skips_a_question_that_the_blog_does_not_answer():
    question = make_question("write me a poem about cats", expected_sections=[])
    search = FakeSearch(["My hobbies"])

    assert evaluate(search, [question], tops=[2]) == []


def test_recall_is_the_average_part_found():
    rows = [
        {"expected": 2, "found": {8: 1}},  # found 1 of 2: 50%
        {"expected": 1, "found": {8: 1}},  # found 1 of 1: 100%
    ]

    assert recall(rows, top=8) == 0.75


def test_mean_reciprocal_rank_is_the_average_of_1_divided_by_the_rank():
    rows = [
        {"first_rank": 1},  # 1 / 1 = 1
        {"first_rank": 2},  # 1 / 2 = 0.5
        {"first_rank": None},  # not found = 0
    ]

    assert mean_reciprocal_rank(rows) == 0.5


def test_report_shows_the_note_the_commit_and_the_scores():
    rows = [{
        "id": 4,
        "question": "what have you built?",
        "expected": 2,
        "first_rank": 1,
        "found": {8: 1},
        "words": {8: 900},
    }]

    report = report_markdown(rows, tops=[8], commit="abc123", note="baseline")

    assert "Note: baseline" in report
    assert "Commit: abc123" in report
    assert "| 8 | 50% | 900 |" in report
    assert "| 4 | what have you built? | 1/2 | 1 |" in report
