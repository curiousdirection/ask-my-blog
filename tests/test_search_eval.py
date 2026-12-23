from ask_my_blog.articles import Article
from ask_my_blog.knowledge_base import KnowledgeBase
from ask_my_blog.search_eval import evaluate, mean_reciprocal_rank, recall, report_markdown

URL = "https://learnitmyway.com/post/"
POST = Article(
    title="Post", date="2020-01-01", url=URL, excerpt="", external_url=None,
    body="## Best\n\ncache cache cache\n\n## Second\n\ncache and some other words here\n\n## Unrelated\n\nnothing\n",
)


def question(id, text, *sections):
    return {"id": id, "question": text, "expected_sections": [{"url": URL, "section": s} for s in sections]}


def test_evaluate_counts_the_expected_sections_and_skips_questions_without_them():
    rows = evaluate(KnowledgeBase([POST]), [
        question(1, "cache", "Second", "Unrelated"),
        question(2, "cache"),
    ], tops=[1, 8])

    assert [r["id"] for r in rows] == [1]
    assert rows[0]["found"] == {1: 0, 8: 1}
    assert rows[0]["first_rank"] == 2


def test_metrics_are_averages_over_the_questions():
    rows = evaluate(KnowledgeBase([POST]), [
        question(1, "cache", "Best"),
        question(2, "cache", "Second"),
        question(3, "cache", "Unrelated"),
    ], tops=[1, 8])

    assert recall(rows, 1) == 1 / 3
    assert recall(rows, 8) == 2 / 3
    assert mean_reciprocal_rank(rows) == (1 + 1 / 2 + 0) / 3


def test_report():
    rows = evaluate(KnowledgeBase([POST]), [question(1, "cache", "Best", "Unrelated")], tops=[8])
    report = report_markdown(rows, [8], commit="abc123", note="baseline")

    assert "Note: baseline" in report
    assert "Commit: abc123" in report
    assert "| 8 | 50% |" in report
    assert "| 1 | cache | 1/2 | 1 |" in report
