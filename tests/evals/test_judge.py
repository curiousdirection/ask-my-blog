import json

import pytest
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel

from ask_my_blog.answer import AnswerError
from ask_my_blog.evals import judge
from ask_my_blog.evals.judge import CHECKED_GRADES
from ask_my_blog.evals.run_questions import ARTICLE_QUESTIONS


@pytest.fixture
def one_bad_and_one_good_answer(tmp_path, monkeypatch):
    """The files that the command reads, and a fake judge that passes both answers."""
    def write(name, data):
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")

    url = "https://learnitmyway.com/n8n/"
    article = {"title": "n8n", "date": "2026-10-12", "url": url, "excerpt": "", "external_url": None, "body": "I wrote no code."}
    write("articles.json", {"articles": [article]})
    checked = {"article": url, "question": "do I need to code?", "graded_by": "author"}
    write("grades.json", [
        {**checked, "id": "bad", "answer": "You never need to code.", "grade": "fail", "reason": "Promises too much"},
        {**checked, "id": "good", "answer": "David wrote no code.", "grade": "pass", "reason": ""},
    ])

    passes_everything = TestModel(custom_output_args={"unsupported": [], "missing": [], "reason": "Looks fine.", "grade": "pass"})
    fake_judge = Agent(passes_everything, output_type=judge.Grade)
    monkeypatch.setattr(judge, "build_judge", lambda *args: fake_judge)
    monkeypatch.setattr(judge, "CHECKED_GRADES", tmp_path / "grades.json")
    monkeypatch.setattr(judge, "RESULTS", tmp_path)
    monkeypatch.setattr("sys.argv", ["test-judge", "--articles", str(tmp_path / "articles.json")])


def test_report_shows_that_the_judge_missed_a_bad_answer(one_bad_and_one_good_answer, tmp_path):
    judge.main()

    report = next(tmp_path.glob("judge-*.md")).read_text(encoding="utf-8")
    assert "Bad answers that the judge graded bad: 0/1" in report
    assert "Good answers that the judge graded good: 1/1" in report
    assert "### bad\n\n**Question:** do I need to code?" in report
    assert "### good" not in report


def test_an_error_for_one_answer_keeps_the_other_grades(one_bad_and_one_good_answer, tmp_path, monkeypatch):
    grade_answer = judge.grade_answer

    def no_grade_for_the_bad_answer(agent, article, question, answer):
        if answer == "You never need to code.":
            raise AnswerError("Token limit exceeded")
        return grade_answer(agent, article, question, answer)

    monkeypatch.setattr(judge, "grade_answer", no_grade_for_the_bad_answer)
    judge.main()

    report = next(tmp_path.glob("judge-*.md")).read_text(encoding="utf-8")
    assert "Good answers that the judge graded good: 1/1" in report
    assert "- **bad** (do I need to code?): Token limit exceeded" in report


def test_checked_grades_match_the_questions_and_leave_out_held_out_questions():
    questions = {q["id"]: q for q in json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8"))}
    rows = json.loads(CHECKED_GRADES.read_text(encoding="utf-8"))
    assert len({r["id"] for r in rows}) == len(rows) == 30
    for r in rows:
        assert r["question"] == questions[r["question_id"]]["question"]
        assert not questions[r["question_id"]]["held_out"]
        assert r["grade"] in ("pass", "fail")
