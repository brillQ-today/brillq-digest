"""The rules that score the answers of models in validation/answers.py."""

import runpy
from pathlib import Path

import pytest

FILE = Path(__file__).resolve().parent.parent / "validation" / "answers.py"
pytestmark = pytest.mark.skipif(not FILE.exists(), reason="the package with the source has no measurement")


@pytest.fixture(scope="module")
def answers():
    return runpy.run_path(str(FILE), run_name="answers")


@pytest.mark.parametrize(("given", "right", "expected"), [
    ("0.87", "0.868", True), ("0.86", "0.868", False), ("-0.87", "0.868", False), ("12.3%", "12.3", True), ("1,234", "1234", True),
    ("512300", "512329", True), ("1981", "1973", False), ("0.0001", "0.000", False), ("7.46e+21", "7.46e21", True),
    ("904, 916", "904, 917", False), ("904,916", "904, 916", True), ("Nigeria.", "nigeria", True), ("normal", "not normal", False),
    ("", "", True), ("", "Nigeria", False), ("none", "", False)])
def test_an_answer_is_right_with_the_same_words_or_the_same_number(answers, given, right, expected):
    assert answers["same"](given, right) is expected


def test_the_authors_ask_for_every_decimal(answers):
    strict = answers["same_to_the_authors"]
    assert strict("0.868", "0.868") and strict("0.8680", "0.868") and not strict("0.87", "0.868") and not strict("Nigeria.", "Nigeria")


@pytest.mark.parametrize(("kind", "reply", "expected"), [
    ("tables", "So @mean[1.0], or rather\n@mean[2.0] and @kind[a b]", "@mean[1.0] @mean[2.0] @kind[a b]"), ("tables", "I cannot say.", ""),
    ("series", "It rises.\n**Answer:** B) Linear", "B"), ("series", "Answer: The right option is C.", "C"), ("series", "It is flat.\nA", "A"),
    ("series", "Answer: none of them", ""), ("cells", "See row 38.\nAnswer: **November 11, 1972**.", "November 11, 1972"), ("cells", "4", "4")])
def test_the_scored_part_of_a_reply(answers, kind, reply, expected):
    assert answers["essence"](kind, reply) == expected


def test_every_part_of_an_answer_counts_and_the_last_value_holds(answers):
    question = answers["Question"]("tables", "1", "a.csv", None, "", {"mean": "2.0", "kind": "normal"})
    right = answers["is_right"]
    assert right(question, "@mean[1.0] @mean[2.0] @kind[Normal]")
    assert not right(question, "@mean[2.0]")
    assert not right(question, "@mean[2.0] @kind[Normal]", answers["same_to_the_authors"])
    cell = answers["Question"]("cells", "2", "b.csv", None, "", "Zoë (singer)")
    assert right(cell, "zoe") and right(cell, "“Zoë”") and not right(cell, "Zoo")
    assert not right(answers["Question"]("cells", "3", "b.csv", None, "", "1973"), "1974")
