"""Check saved one-article answers for failures that simple code can find."""

import argparse
import json
import re
from pathlib import Path

ARTICLE_QUESTIONS = Path("evals/article_questions.json")
MAX_WORDS = 150

# Quotes from the author, and sentences for the reader to say, can use "I".
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|`[^`\n]*`|^\s*>.*$', re.MULTILINE)
# "I/O" is not a pronoun.
WRONG_PERSON = re.compile(r"\bI\b(?!/)|\b(?i:my|me|mine|myself|he|him|his|himself|she|her|hers|herself)\b")
NOT_COVERED = re.compile(
    r"\b(?:does not|doesn['’]t|no)\s+(?:\w+\s+)?(?:address|answer|compar|cover|describ|discuss|mention|provid)",
    re.IGNORECASE,
)
# "The article doesn't say that AI built it" can be a good answer, so this counts only when the article has no answer.
NOT_SAID = re.compile(r"\b(?:does not|doesn['’]t)\s+(?:say|state)\b", re.IGNORECASE)


def check_answer(text: str, question: dict) -> list[str]:
    """What is wrong with the answer. An empty list means that the checks found nothing."""
    plain = text.replace("*", "")
    failures = []

    words = sum(any(c.isalnum() for c in word) for word in plain.split())
    if words > MAX_WORDS:
        failures.append(f"{words} words")

    unquoted = QUOTED.sub("", plain)
    pronoun = WRONG_PERSON.search(unquoted)
    if pronoun:
        failures.append(f'uses "{pronoun[0]}"')

    if not question["sections"]:
        if not NOT_COVERED.search(plain) and not NOT_SAID.search(plain):
            failures.append("does not say that the article has no answer")
    elif not question.get("partly_covered"):
        # A good answer can say later that the article leaves out a detail.
        first_sentence = re.split(r"(?<=[.!?])\s", unquoted.strip(), maxsplit=1)[0]
        if NOT_COVERED.search(first_sentence):
            failures.append("says that the article has no answer")
    return failures


def summary(rows: list[dict], questions: list[dict]) -> str:
    """The failures in a saved run. Held-out questions get a count only, so that nobody tunes to them."""
    by_id = {q["id"]: q for q in questions}
    lines = []
    passed = {False: 0, True: 0}
    total = {False: 0, True: 0}
    for row in rows:
        question = by_id[row["id"]]
        if question["question"] != row["question"]:
            raise ValueError(f"question {row['id']} changed after this run")
        failures = check_answer(row["answer"], question)
        held_out = question["held_out"]
        total[held_out] += 1
        passed[held_out] += not failures
        if failures and not held_out:
            lines.append(f"{row['id']:>2}. {row['question']} -> {'; '.join(failures)}")
    lines.append(f"Passed: {passed[False]}/{total[False]}. Held out: {passed[True]}/{total[True]}.")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Check the answers of saved one-article runs. Makes no model calls.")
    parser.add_argument("results", type=Path, nargs="+", help="for example results/one-article-20261226T102156Z.json")
    args = parser.parse_args()
    questions = json.loads(ARTICLE_QUESTIONS.read_text(encoding="utf-8"))
    for path in args.results:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["version"] != "one-article":
            parser.error(f"{path} is not a one-article run")
        print(f"{path} ({saved['model']}, {saved['note']})")
        print(summary(saved["rows"], questions), end="\n\n")
