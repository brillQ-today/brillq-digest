"""The rules that score the answers of models in validation/answers.py."""

import contextlib
import json
import runpy
import sys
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


def test_replies_are_put_together_before_all_of_them_are_there(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(FILE.parent))
    monkeypatch.delitem(sys.modules, "open_models", raising=False)
    answers = runpy.run_path(str(FILE), run_name="answers")
    answers["collect"].__globals__["STORED"] = tmp_path / "answers.csv"
    row = {"set": "cells", "view": "rows", "id": "7", "shown": 12, "complete": True}
    first, second = list(__import__("open_models").MODELS)[:2]
    (tmp_path / "a.jsonl").write_text("".join(json.dumps(line) + "\n" for line in (
        {**row, "model": first, "text": "Answer: 4"}, {**row, "model": second, "text": "Answer: 5"}, {**row, "model": first, "text": "4", "id": "8"})))
    answers["collect"](tmp_path)
    lines = (tmp_path / "answers.csv").read_text().splitlines()
    assert lines[0] == f"set,id,view,tokens,fingerprint,{first},{second}"
    assert sorted(lines[1:]) == ["cells,7,rows,12,,4,5", "cells,8,rows,12,,4,(not asked)"]
    assert "3 answers of 2 models, 0 of them cut off" in capsys.readouterr().out

    for run, text in (("1002", "Answer: 6"), ("1001", "Answer: 9")):
        (tmp_path / run).mkdir()
        (tmp_path / run / "a.jsonl").write_text(json.dumps({**row, "model": second, "text": text, "shown": 11}) + "\n")
    (tmp_path / "a.jsonl").rename(tmp_path / "1001" / "b.jsonl")
    answers["collect"](tmp_path)
    assert sorted((tmp_path / "answers.csv").read_text().splitlines()[1:]) == ["cells,7,rows,11,,4,6", "cells,8,rows,12,,4,(not asked)"]
    assert "3 answers of 2 models" in capsys.readouterr().out


def test_the_table_says_what_the_models_were_shown(tmp_path, monkeypatch):
    """By a fingerprint, when all of them were shown the same. Older replies come without one and keep that of the table."""
    monkeypatch.syspath_prepend(str(FILE.parent))
    monkeypatch.delitem(sys.modules, "open_models", raising=False)
    answers = runpy.run_path(str(FILE), run_name="answers")
    answers["collect"].__globals__["STORED"] = tmp_path / "answers.csv"
    first, second = list(__import__("open_models").MODELS)[:2]
    (tmp_path / "answers.csv").write_text(f"set,id,view,tokens,fingerprint,{first},{second}\ncells,7,rows,12,old,4,5\n")

    def told(number, *replies):
        row = {"set": "cells", "view": "rows", "id": "7", "shown": 12, "complete": True, "text": "4"}
        (tmp_path / number).mkdir()
        (tmp_path / number / "a.jsonl").write_text("".join(json.dumps(row | reply) + "\n" for reply in replies))
        answers["collect"](tmp_path)
        return answers["stored"]()["cells", "7", "rows"]["fingerprint"]

    assert told("1001", {"model": first}, {"model": second}) == "old"
    assert told("1002", {"model": first, "fingerprint": "new"}) == ""
    assert told("1003", {"model": second, "fingerprint": "new"}) == "new"


def test_only_what_reads_otherwise_is_asked_again(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(FILE.parent))
    monkeypatch.delitem(sys.modules, "open_models", raising=False)
    answers = runpy.run_path(str(FILE), run_name="answers")
    answers["ask"].__globals__["tokens"] = len

    class Model:
        def ask(self, messages, limit, slot):
            return {"text": messages[1]["content"], "complete": True}

    monkeypatch.setattr(__import__("open_models"), "serving", lambda model, cache: contextlib.nullcontext(Model()))
    one, two = (answers["Question"]("series", number, "a template", [values], "Up or down?", "A") for number, values in (("1", [1, 2]), ("2", [2, 1])))
    known = {("series", "1", "values"): answers["fingerprint"](answers["shown"]("values", one)), ("series", "2", "values"): "that of another text"}
    for stored, ids in ((known, ["2"]), ({}, ["1", "2"])):
        answers["ask"]("a model", [one, two], ["values"], tmp_path, tmp_path / "a.jsonl", stored)
        replies = [json.loads(line) for line in (tmp_path / "a.jsonl").read_text().splitlines()]
        assert [reply["id"] for reply in replies] == ids
        assert "2 values: 2, 1" in replies[-1]["text"] and replies[-1]["fingerprint"] == answers["fingerprint"](answers["shown"]("values", two))
