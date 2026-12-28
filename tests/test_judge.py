import json

import pytest
from pydantic_ai import Agent, ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from ask_my_blog import judge
from ask_my_blog.evals import ARTICLE_QUESTIONS
from ask_my_blog.judge import CHECKED_GRADES, RESULTS, load_checked


def pass_everything(messages, info):
    assert "Promises too much" not in str(messages) + info.instructions  # the judge must not see the checked grade
    grade = {"unsupported": [], "missing": [], "reason": "Looks fine.", "grade": "pass"}
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, grade)])


@pytest.fixture
def one_bad_and_one_good_answer(tmp_path, monkeypatch):
    """The files that the command reads, and a fake judge that passes both answers."""
    def write(name, data):
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")

    url = "https://learnitmyway.com/n8n/"
    article = {"title": "n8n", "date": "2026-10-12", "url": url, "excerpt": "", "external_url": None, "body": "I wrote no code."}
    write("articles.json", {"articles": [article]})
    write("run.json", {"rows": [
        {"id": 1, "article": url, "answer": "You never need to code."},
        {"id": 2, "article": url, "answer": "The author wrote no code."},
    ]})
    checked = {"run": "run.json", "question": "do I need to code?", "graded_by": "author"}
    write("grades.json", [
        {**checked, "id": "bad", "question_id": 1, "grade": "fail", "reason": "Promises too much"},
        {**checked, "id": "good", "question_id": 2, "grade": "pass", "reason": ""},
    ])

    fake_judge = Agent(FunctionModel(pass_everything), output_type=judge.Grade)
    monkeypatch.setattr(judge, "build_judge", lambda *args: fake_judge)
    monkeypatch.setattr(judge, "CHECKED_GRADES", tmp_path / "grades.json")
    monkeypatch.setattr(judge, "RESULTS", tmp_path)
    monkeypatch.setattr("sys.argv", ["test-judge", "--articles", str(tmp_path / "articles.json")])


def test_report_shows_that_the_judge_missed_a_bad_answer(one_bad_and_one_good_answer, tmp_path):
    judge.main()

    report = next(tmp_path.glob("judge-*.md")).read_text(encoding="utf-8")
    assert "Bad answers that the judge fails: 0/1" in report
    assert "Good answers that the judge passes: 1/1" in report
    assert "### bad. do I need to code?" in report
    assert "### good." not in report


def test_checked_grades_match_saved_answers_and_leave_out_held_out_questions():
    questions = {q["id"]: q for q in json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8"))}
    rows = load_checked(CHECKED_GRADES, RESULTS)
    assert len({r["id"] for r in rows}) == len(rows) == 30
    for r in rows:
        assert r["question"] == questions[r["question_id"]]["question"]
        assert not questions[r["question_id"]]["held_out"]
        assert r["grade"] in ("pass", "fail")
