from textwrap import dedent

from ask_my_blog.articles import Article
from ask_my_blog.knowledge_base import KnowledgeBase
from ask_my_blog.search_eval import evaluate, mean_reciprocal_rank, recall, report_markdown

URL = "https://learnitmyway.com/post/"

# A search for "cache" finds "Often" first and "Once" second. It does not find "Never".
POST = Article(
    title="Post",
    date="2020-01-01",
    url=URL,
    excerpt="",
    external_url=None,
    body=dedent("""\
        ## Often

        cache cache cache

        ## Once

        cache and some other words here

        ## Never

        nothing
        """),
)


def cache_question(id, expected_sections):
    return {
        "id": id,
        "question": "cache",
        "expected_sections": [{"url": URL, "section": section} for section in expected_sections],
    }


def test_counts_the_expected_sections_in_the_best_chunks():
    questions = [cache_question(1, expected_sections=["Once", "Never"])]

    [row] = evaluate(KnowledgeBase([POST]), questions, tops=[1, 8])

    assert row["expected"] == 2
    assert row["found"][1] == 0  # the best chunk is "Often", which we did not expect
    assert row["found"][8] == 1  # "Once", but not "Never"
    assert row["first_rank"] == 2  # "Once" is the second result


def test_skips_questions_without_expected_sections():
    questions = [
        cache_question(1, expected_sections=["Once"]),
        cache_question(2, expected_sections=[]),
    ]

    rows = evaluate(KnowledgeBase([POST]), questions, tops=[8])

    assert [row["id"] for row in rows] == [1]


def test_metrics_are_averages_over_the_questions():
    questions = [
        cache_question(1, expected_sections=["Often"]),
        cache_question(2, expected_sections=["Once"]),
        cache_question(3, expected_sections=["Never"]),
    ]

    rows = evaluate(KnowledgeBase([POST]), questions, tops=[1, 8])

    assert recall(rows, top=1) == 1 / 3  # only "Often" is the best chunk
    assert recall(rows, top=8) == 2 / 3  # "Often" and "Once"
    assert mean_reciprocal_rank(rows) == (1 / 1 + 1 / 2 + 0) / 3  # ranks 1, 2 and not found


def test_report():
    questions = [cache_question(1, expected_sections=["Often", "Never"])]
    rows = evaluate(KnowledgeBase([POST]), questions, tops=[8])

    report = report_markdown(rows, [8], commit="abc123", note="baseline")

    assert "Note: baseline" in report
    assert "Commit: abc123" in report
    assert "| 8 | 50% |" in report
    assert "| 1 | cache | 1/2 | 1 |" in report
