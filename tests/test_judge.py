import json

from pydantic_ai import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from ask_my_blog.articles import Article
from ask_my_blog.evals import ARTICLE_QUESTIONS
from ask_my_blog.judge import CHECKED_GRADES, RESULTS, agreement, build_judge, grade_all, load_checked, report_markdown

ARTICLE = Article(
    title="My first impressions of n8n",
    date="2026-10-12",
    url="https://learnitmyway.com/n8n-first-impressions/",
    excerpt="",
    external_url=None,
    body="I didn't write any code.\n",
)


def row(id, grade, judge_grade, graded_by="author"):
    return {
        "id": id,
        "question": "do I need to know how to code?",
        "answer": "No.\n\nNobody does.",
        "grade": grade,
        "reason": "",
        "graded_by": graded_by,
        "judge_grade": judge_grade,
        "judge_reason": "It promises too much.",
        "judge_claims": [
            {"claim": "Nobody needs to know how to code.", "evidence": None},
            {"claim": "The author wrote no code.", "evidence": "I didn't write any code."},
        ],
        "judge_points": [{"point": "Agent mode built it.", "in_answer": False}, {"point": "No code.", "in_answer": True}],
        "cost_usd": 0.001,
    }


def test_judge_gets_the_article_the_question_and_the_answer_but_not_the_expected_grade():
    seen = []

    def respond(messages, info):
        seen.append((messages, info))
        output = {
            "claims": [{"claim": "nobody does", "evidence": None}],
            "points": [],
            "reason": "Too general.",
            "grade": "fail",
        }
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])

    judge = build_judge()
    judge.model = FunctionModel(respond)
    checked = {
        "id": "a26",
        "article": ARTICLE.url,
        "question": "do I need to know how to code?",
        "answer": "No, nobody does.",
        "grade": "pass",
        "reason": "secret reason",
        "graded_by": "author",
    }
    [graded] = grade_all(judge, [ARTICLE], [checked], progress=lambda line: None)

    assert (graded["grade"], graded["judge_grade"], graded["judge_reason"]) == ("pass", "fail", "Too general.")
    [(messages, info)] = seen
    prompt = messages[0].parts[-1].content
    assert "I didn't write any code." in info.instructions
    assert "do I need to know how to code?" in prompt
    assert "No, nobody does." in prompt
    assert "secret reason" not in info.instructions + prompt


def test_agreement_counts_bad_and_good_answers_apart():
    rows = [row("a01", "fail", "pass"), row("a02", "fail", "fail"), row("a03", "pass", "pass")]
    assert agreement(rows) == (
        "- Bad answers that the judge fails: 1/2\n"
        "- Good answers that the judge passes: 1/1"
    )


def test_report_shows_only_the_disagreements_and_their_problems():
    report = report_markdown([row("a01", "pass", "fail"), row("a02", "pass", "pass", "claude")], "test", None, None, None)
    assert "### a01." in report
    assert "- Judge, not supported: Nobody needs to know how to code." in report
    assert "The author wrote no code." not in report
    assert "- Judge, missing: Agent mode built it." in report
    assert "- Judge, missing: No code." not in report
    assert "> No.\n>\n> Nobody does." in report
    assert "### a02." not in report


def test_checked_grades_match_saved_answers_and_leave_out_held_out_questions():
    questions = {q["id"]: q for q in json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8"))}
    rows = load_checked(CHECKED_GRADES, RESULTS)
    assert len({r["id"] for r in rows}) == len(rows) == 30
    for r in rows:
        assert r["question"] == questions[r["question_id"]]["question"]
        assert not questions[r["question_id"]]["held_out"]
        assert r["grade"] in ("pass", "fail")
