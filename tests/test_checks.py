import pytest

from ask_my_blog.checks import check_answer, summary

COVERED = {"id": 8, "question": "why did you move away from postgres?", "sections": ["Decisions"], "held_out": False}
NOT_IN_ARTICLE = {"id": 14, "question": "can I choose my own short link?", "sections": [], "held_out": False}


@pytest.mark.parametrize("text", [
    "The author chose DynamoDB, because it is simpler to run.",
    'You could say: "I would prefer not to say."',
    "You could say: “I would prefer not to say.”",
    "You could say:\n\n> I would like to earn between 50,000 and 55,000.",
    "DynamoDB handles the I/O.",
    "The article doesn’t say that AI built it. A coding agent helped.",
    "DynamoDB is simpler to run. The article does not mention other reasons.",
])
def test_good_answers_pass(text):
    assert check_answer(text, COVERED) == []


@pytest.mark.parametrize("text, word", [
    ("The article points to two things I’d reconsider.", "I"),
    ("Based on my experience, it is worth trying.", "my"),
    ("He links to another article.", "He"),
    ('"I" is fine in a quote, but I am not.', "I"),
])
def test_finds_the_wrong_person(text, word):
    assert check_answer(text, COVERED) == [f'uses "{word}"']


def test_finds_a_long_answer():
    assert check_answer("word " * 150, COVERED) == []
    assert check_answer("- word\n" * 151, COVERED) == ["151 words"]


def test_finds_a_wrong_claim_that_the_article_has_no_answer():
    text = "The article does **not** mention moving away from Postgres. The design uses DynamoDB."
    assert check_answer(text, COVERED) == ["says that the article has no answer"]
    assert check_answer(text, {**COVERED, "partly_covered": True}) == []


@pytest.mark.parametrize("text", [
    "The article doesn’t cover custom links.",
    "No. The codes are random; it doesn’t say users can choose their own.",
    "There is no mention of custom links.",
])
def test_accepts_that_the_article_has_no_answer(text):
    assert check_answer(text, NOT_IN_ARTICLE) == []


def test_finds_an_answer_that_is_not_in_the_article():
    assert check_answer("Yes, type your own code.", NOT_IN_ARTICLE) == ["does not say that the article has no answer"]


def test_summary_shows_only_a_count_for_held_out_questions():
    questions = [COVERED, {**NOT_IN_ARTICLE, "held_out": True}]
    rows = [
        {"id": 8, "question": COVERED["question"], "answer": "I moved."},
        {"id": 14, "question": NOT_IN_ARTICLE["question"], "answer": "Yes."},
    ]
    assert summary(rows, questions) == (
        ' 8. why did you move away from postgres? -> uses "I"\n'
        "Passed: 0/1. Held out: 0/1."
    )


def test_summary_rejects_a_question_that_changed():
    with pytest.raises(ValueError, match="question 8 changed"):
        summary([{"id": 8, "question": "why DynamoDB?", "answer": "It is simpler."}], [COVERED])
