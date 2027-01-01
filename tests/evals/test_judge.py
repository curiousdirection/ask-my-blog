import json

import pytest
from pydantic_ai import Agent, ModelResponse, ToolCallPart
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.models.function import FunctionModel

from ask_my_blog.evals import judge
from ask_my_blog.evals.judge import CHECKED_GRADES
from ask_my_blog.evals.run_questions import ARTICLE_QUESTIONS


URL = "https://learnitmyway.com/n8n/"
LOOKS_FINE = {"unsupported": [], "missing": [], "reason": "Looks fine.", "grade": "pass"}


def passes_everything(messages, info):
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, LOOKS_FINE)])


@pytest.fixture
def run_test_judge(tmp_path, monkeypatch):
    """Runs the command on one bad and one good answer with a fake judge, and returns the report."""
    article = {"title": "n8n", "date": "2026-10-12", "url": URL, "excerpt": "", "external_url": None, "body": "I wrote no code."}
    (tmp_path / "articles.json").write_text(json.dumps({"articles": [article]}), encoding="utf-8")
    checked = {"article": URL, "question": "do I need to code?", "graded_by": "author"}
    (tmp_path / "grades.json").write_text(json.dumps([
        {**checked, "id": "bad", "answer": "You never need to code.", "grade": "fail", "reason": "Promises too much"},
        {**checked, "id": "good", "answer": "David wrote no code.", "grade": "pass", "reason": ""},
    ]), encoding="utf-8")
    monkeypatch.setattr(judge, "CHECKED_GRADES", tmp_path / "grades.json")
    monkeypatch.setattr(judge, "RESULTS", tmp_path)
    monkeypatch.setattr("sys.argv", ["test-judge", "--articles", str(tmp_path / "articles.json")])

    def run(model):
        monkeypatch.setattr(judge, "build_judge", lambda *args: Agent(FunctionModel(model), output_type=judge.Grade))
        judge.main()
        return next(tmp_path.glob("judge-*.md")).read_text(encoding="utf-8")

    return run


def test_report_shows_that_the_judge_missed_a_bad_answer(run_test_judge):
    report = run_test_judge(passes_everything)

    assert "Bad answers that the judge graded bad: 0/1" in report
    assert "Good answers that the judge graded good: 1/1" in report
    assert "### bad\n\n**Question:** do I need to code?" in report
    assert "### good" not in report
    assert "without a grade" not in report


@pytest.mark.parametrize("no_answer, error", [
    (ModelResponse(parts=[]), "Exceeded maximum output retries"),
    (ModelResponse(parts=[], finish_reason="length"), "token limit"),
])
def test_an_error_for_one_answer_keeps_the_other_grades(run_test_judge, no_answer, error):
    def fails_on_the_bad_answer(messages, info):
        return no_answer if "You never need to code." in str(messages) else passes_everything(messages, info)

    report = run_test_judge(fails_on_the_bad_answer)

    assert "Good answers that the judge graded good: 1/1" in report
    assert "### bad" not in report
    assert "- **bad** (do I need to code?): The model gave no usable answer" in report
    assert error in report


def test_stops_when_the_model_does_not_accept_the_first_request(run_test_judge):
    def no_access(messages, info):
        raise ModelAPIError("fake", "no access")

    with pytest.raises(SystemExit, match="no access"):
        run_test_judge(no_access)


def test_checked_grades_match_the_questions_and_leave_out_held_out_questions():
    questions = {q["id"]: q for q in json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8"))}
    rows = json.loads(CHECKED_GRADES.read_text(encoding="utf-8"))
    assert len({r["id"] for r in rows}) == len(rows) == 30
    for r in rows:
        assert r["question"] == questions[r["question_id"]]["question"]
        assert r["article"] == questions[r["question_id"]]["article"]
        assert not questions[r["question_id"]]["held_out"]
        assert r["grade"] in ("pass", "fail")
        assert r["graded_by"] in judge.GRADERS
