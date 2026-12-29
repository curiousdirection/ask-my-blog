"""Check the format of one-article answers: the third person and the length."""

import argparse
import json
import re
from pathlib import Path

# The prompt asks for at most 150 words, but a model can only estimate the length.
MAX_WORDS = 180

# Quotes from the author, and sentences for the reader to say, can use "I".
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|`[^`\n]*`|^\s*>.*$', re.MULTILINE)
# "I/O" is not a pronoun.
WRONG_PERSON = re.compile(r"\bI\b(?!/)|\b(?i:my|me|mine|myself|he|him|his|himself|she|her|hers|herself)\b")


def check_answer(text: str) -> list[str]:
    """The format rules that the answer breaks."""
    plain = text.replace("*", "")
    failures = []

    words = sum(any(c.isalnum() for c in word) for word in plain.split())
    if words > MAX_WORDS:
        failures.append(f"{words} words")

    pronoun = WRONG_PERSON.search(QUOTED.sub("", plain))
    if pronoun:
        failures.append(f'uses "{pronoun[0]}"')
    return failures


def summary(rows: list[dict]) -> str:
    """The answers that break a format rule. Held-out questions get a count only, so that nobody tunes to them."""
    lines = []
    passed = {False: 0, True: 0}
    total = {False: 0, True: 0}
    for row in rows:
        failures = check_answer(row["answer"])
        held_out = row["held_out"]
        total[held_out] += 1
        passed[held_out] += not failures
        if failures and not held_out:
            lines.append(f"{row['id']:>2}. {row['question']} -> {'; '.join(failures)}")
    lines.append(f"Format passed: {passed[False]}/{total[False]}. Held out: {passed[True]}/{total[True]}.")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Check the format of the answers in saved one-article runs. Makes no model calls.")
    parser.add_argument("results", type=Path, nargs="+", help="for example results/one-article-20261226T102156Z.json")
    args = parser.parse_args()
    for path in args.results:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["version"] != "one-article":
            parser.error(f"{path} is not a one-article run")
        print(f"{path} ({saved['model']}, {saved['note']})")
        print(summary(saved["rows"]), end="\n\n")
