import pytest

from ask_my_blog.evals.checks import check_answer, summary


@pytest.mark.parametrize("text", [
    "David chose DynamoDB, because he found it simpler to run.",
    'You could say: "I would prefer not to say."',
    "You could say: “I would prefer not to say.”",
    "You could say:\n\n> I would like to earn between 50,000 and 55,000.",
    "DynamoDB handles the I/O.",
])
def test_good_format_passes(text):
    assert check_answer(text) == []


@pytest.mark.parametrize("text, word", [
    ("The article points to two things I’d reconsider.", "I"),
    ("Based on my experience, it is worth trying.", "my"),
    ("She links to another article.", "She"),
    ('"I" is fine in a quote, but I am not.', "I"),
])
def test_finds_the_wrong_person(text, word):
    assert check_answer(text) == [f'uses "{word}"']


def test_finds_a_long_answer():
    assert check_answer("word " * 180) == []
    assert check_answer("- word\n" * 181) == ["181 words"]


def test_summary_shows_only_a_count_for_held_out_questions():
    rows = [
        {"id": 8, "question": "why did you move?", "answer": "I moved.", "held_out": False},
        {"id": 14, "question": "can I choose?", "answer": "She says no.", "held_out": True},
    ]
    assert summary(rows) == (
        ' 8. why did you move? -> uses "I"\n'
        "Format passed: 0/1. Held out: 0/1."
    )
