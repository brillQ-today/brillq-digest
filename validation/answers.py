"""What a digest does to the answers of a model: public questions about data, answered by open models that are shown
the data in different ways.

    python validation/answers.py ask --model gemma-4-e4b --part 1/8    asks on this machine and writes the answers
    python validation/answers.py ask --model gemma-4-e4b --changed     asks only where a digest reads otherwise than the
                                                                       one to which the stored answer was given
    python validation/answers.py collect FOLDER                        puts the answers of all parts into answers.csv

The questions and their right answers were written by others:

- ``tables``: InfiAgent-DABench, questions of analysis about CSV files. They were made for agents that run Python. Here
  the model runs nothing and has only what it is shown, so many of them cannot be answered from any text.
- ``series``: TimeSeriesExam, multiple choice about one or two series of values, a third of the questions by a hash.
- ``cells``: WikiTableQuestions, questions about single cells of small tables, 150 of them by a hash. A digest leaves
  cells out, so this is where it has to lose.

Every model answers every question with every view of the data. That takes hours and is done on request;
``run.py`` scores the stored answers each time it runs.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
import re
import sys
import time
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from queue import SimpleQueue
from typing import Any

HERE = Path(__file__).resolve().parent
STORED = HERE / "answers.csv"
NOT_ASKED = "(not asked)"
SOURCES: dict[str, dict[str, Any]] = {
    "dabench": {
        "name": "InfiAgent-DABench (Hu et al., arXiv 2401.05507)", "url": "https://github.com/InfiAgent/InfiAgent",
        "commit": "3d6c4a70198e0a41fadf539f5b43c88b8c1a2d9c", "licence": "Apache-2.0", "paths": ["/examples/DA-Agent/data/"]},
    "timeseriesexam": {
        "name": "TimeSeriesExam (Cai et al., arXiv 2410.14752)",
        "url": "https://github.com/moment-timeseries-foundation-model/TimeSeriesExam",
        "commit": "384cf50864860c65e962b441eaa4c201857a06f8", "licence": "MIT", "paths": ["/output/round_3_folder/qa_dataset.json"]},
    "wikitablequestions": {
        "name": "WikiTableQuestions (Pasupat and Liang, arXiv 1508.00305)", "url": "https://github.com/ppasupat/WikiTableQuestions",
        "commit": "7d455a5a707b96341ef72aff9428749d443d8aa9", "licence": "CC-BY-SA-4.0",
        "paths": ["/data/pristine-unseen-tables.tsv", "/csv/*/*.csv"]},
}
VIEWS = {"tables": ("digest 800", "digest 200", "rows 800", "rows 8000", "describe 800", "nothing"),
         "series": ("digest 400", "values", "nothing"), "cells": ("digest 800", "rows")}
SYSTEM = "You answer questions about data. You cannot run code: use only what you are shown."
THINK = "First work it out in at most three short sentences. "
GUESS = " When what you are shown is not enough, give your best estimate."
ENDINGS = {
    "tables": THINK + "Then write the answer on the last line in exactly the answer format, with a value in every pair of brackets." + GUESS,
    "series": THINK + 'Then write "Answer:" and the letter of the right option on the last line.' + GUESS,
    "cells": THINK + 'Then write "Answer:" and the answer itself, as short as possible, on the last line.' + GUESS}


@dataclass(frozen=True)
class Question:
    set: str
    id: str
    source: str  # the table or the template that it shares with other questions
    data: Any
    text: str
    answer: Any
    level: str = ""  # how hard it is, in the words of its authors


def hashed(name: str) -> int:
    return int(hashlib.sha256(name.encode()).hexdigest(), 16)


# --- the questions ---------------------------------------------------------------------------------------

def table_questions(folder: Path) -> Iterator[Question]:
    data = folder / "examples" / "DA-Agent" / "data"
    right = {row["id"]: dict(row["common_answers"]) for row in map(json.loads, _lines(data / "da-dev-labels.jsonl"))}
    for row in map(json.loads, _lines(data / "da-dev-questions.jsonl")):
        text = f"Question: {row['question']}\nConstraints: {row['constraints']}\nAnswer format: {row['format']}"
        yield Question("tables", str(row["id"]), row["file_name"], data / "da-dev-tables" / row["file_name"], text, right[row["id"]], row["level"])


def series_questions(folder: Path) -> Iterator[Question]:
    for row in json.loads((folder / "output" / "round_3_folder" / "qa_dataset.json").read_text(encoding="utf-8")):
        if hashed(f"series/{row['id']}") % 3:
            continue
        options = [str(option) for option in _list(row["options"])]
        series = [_list(row[key]) for key in ("ts", "ts1", "ts2") if row.get(key)]
        text = "\n".join([f"Question: {row['question']}", *(f"{letter}) {option}" for letter, option in zip("ABCDEFGH", options))])
        yield Question("series", str(row["id"]), f"template {row['tid']}", series, text, "ABCDEFGH"[options.index(str(row["answer"]))])


def cell_questions(folder: Path) -> Iterator[Question]:
    text = (folder / "data" / "pristine-unseen-tables.tsv").read_text(encoding="utf-8")
    rows = [row for row in csv.DictReader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE) if "|" not in row["targetValue"]]
    for row in sorted(rows, key=lambda row: hashed(f"cells/{row['id']}"))[:150]:
        yield Question("cells", row["id"], row["context"], folder / row["context"], f"Question: {row['utterance']}", row["targetValue"])


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _list(value: Any) -> list[Any]:
    return list(ast.literal_eval(value) if isinstance(value, str) else value)


READ: dict[str, tuple[str, Callable[[Path], Iterator[Question]]]] = {
    "tables": ("dabench", table_questions), "series": ("timeseriesexam", series_questions), "cells": ("wikitablequestions", cell_questions)}


def questions(folder: Callable[[str], Path], sets: Iterable[str] = tuple(READ)) -> list[Question]:
    """The questions of these sets. ``folder`` gives the folder of a source."""
    return [question for name in sets for question in READ[name][1](folder(READ[name][0]))]


# --- what the model is shown -----------------------------------------------------------------------------

def _file(path: Path, kind: str) -> str:
    """The text of a CSV file. The tables from Wikipedia write quotes in a way of their own and are written anew."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    if kind == "cells":
        out = io.StringIO()
        csv.writer(out, lineterminator="\n").writerows(csv.reader(io.StringIO(text), escapechar="\\"))
        return out.getvalue()
    return text


@lru_cache(maxsize=1)
def _encoder() -> Any:
    from rs_bpe.bpe import openai

    return openai.o200k_base()


def fingerprint(text: str) -> str:
    """Two texts with the same fingerprint are the same, word for word."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def stored() -> dict[tuple[str, str, str], dict[str, str]]:
    """The rows of answers.csv by question and view."""
    with open(STORED, encoding="utf-8", newline="") as file:
        return {(row["set"], row["id"], row["view"]): row for row in csv.DictReader(file)}


def tokens(text: str) -> int:
    """The tokens of a text in o200k_base, the vocabulary of GPT-4o."""
    return int(_encoder().count(text))


def _fitting(lines: Sequence[str], room: int) -> list[str]:
    """The first lines, as many as the room in tokens of GPT-4o can hold."""
    kept, used = list[str](), 0
    for line in lines:
        used += tokens(line + "\n")
        if used > room:
            break
        kept.append(line)
    return kept


@lru_cache(maxsize=4)
def _table(view: str, path: Path, kind: str) -> str:
    from brillq_digest import digest_table

    what, _, size = view.partition(" ")
    text, room = _file(path, kind), int(size or 10**9)
    if what == "digest":
        return digest_table(text, budget=room, name=path.name)
    if what == "describe":
        import pandas as pd

        frame = pd.read_csv(io.StringIO(text), low_memory=False)
        lines = [f"{len(frame):,} rows x {len(frame.columns)} columns", *frame.describe(include="all").T.to_string().split("\n")]
        return "\n".join(_fitting(lines, room))
    rows = text.splitlines()
    kept = _fitting(rows, room - 12)
    return "\n".join(kept) + (f"\n({len(rows) - len(kept):,} more rows are not shown)" if len(kept) < len(rows) else "")


def shown(view: str, question: Question) -> str:
    """The data as the model sees it."""
    if view == "nothing":
        return "The data is not shown."
    if question.set != "series":
        return f"Table {question.source.rpartition('/')[2]}:\n\n{_table(view, question.data, question.set)}"
    from brillq_digest import digest_series
    from brillq_digest.stats import fmt

    what, _, size = view.partition(" ")
    parts = []
    for number, values in enumerate(question.data, 1):
        name = "time series" if len(question.data) == 1 else f"time series {number}"
        parts.append(digest_series(values, name=name, budget=int(size) // len(question.data)) if what == "digest"
                     else f"{name.capitalize()}, {len(values)} values: {', '.join(fmt(float(v)) for v in values)}")
    return "\n\n".join(parts)


# --- asking ----------------------------------------------------------------------------------------------

def portion(chosen: Sequence[Question], part: str) -> list[Question]:
    """One of several parts of about the same size. Questions about one table stay together: the model reads it once."""
    number, parts = map(int, part.split("/"))
    sources = sorted({(q.set, q.source) for q in chosen}, key=lambda s: hashed("/".join(s)))
    mine = {source for place, source in enumerate(sources) if place % parts == number - 1}
    return [q for q in chosen if (q.set, q.source) in mine]


def ask(model: str, chosen: Sequence[Question], views: Sequence[str], cache: Path, out: Path, known: Mapping[tuple[str, str, str], str]) -> None:
    """Asks every question with every view, apart from those where the text to be shown has the fingerprint that is
    ``known``: that text has been answered."""
    from open_models import serving

    with serving(model, cache) as server, open(out, "w", encoding="utf-8") as file:
        for kind, view in ((name, view) for name in VIEWS for view in VIEWS[name] if not views or view in views):
            together: dict[str, list[tuple[Question, str]]] = defaultdict(list)
            for question in chosen:
                if question.set == kind and known.get((kind, question.id, view)) != fingerprint(data := shown(view, question)):
                    together[question.source].append((question, data))
            workers = 1 if view == "rows 8000" else 4  # the questions at work share the memory of the server
            slots: SimpleQueue[int] = SimpleQueue()
            for slot in range(workers):
                slots.put(slot)

            def answers(some: list[tuple[Question, str]], view: str = view, slots: SimpleQueue[int] = slots) -> list[dict[str, Any]]:
                slot, rows = slots.get(), []
                for question, data in some:
                    user = f"{data}\n\n{question.text}\n\n{ENDINGS[question.set]}"
                    reply = server.ask([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}], limit=1000, slot=slot)
                    rows.append({"model": model, "set": question.set, "view": view, "id": question.id,
                                 "shown": tokens(data), "fingerprint": fingerprint(data)} | reply)
                slots.put(slot)
                return rows

            began, done = time.monotonic(), 0
            with ThreadPoolExecutor(workers) as pool:
                for rows in pool.map(answers, together.values()):
                    file.writelines(json.dumps(row) + "\n" for row in rows)
                    file.flush()
                    done += len(rows)
            if done:
                print(f"{model}, {kind}, {view}: {done} answers in {time.monotonic() - began:.0f} seconds", flush=True)


def essence(kind: str, text: str) -> str:
    """The part of a reply that is scored."""
    if kind == "tables":
        return " ".join(f"@{name}[{value}]" for name, value in re.findall(r"@(\w+)\[(.*?)\]", text))
    said = re.findall(r"answer\W*?:\W*([^\n]*)", text, re.I)
    last = (said[-1] if said else text.strip().rpartition("\n")[2]).strip(" *.")
    if kind == "cells":
        return last[:200]
    letter = re.match(r"\W*([A-H])\b", last) or re.search(r"\b([A-H])\W*$", last)
    return letter[1] if letter else ""


def collect(folder: Path) -> None:
    """All answers in one table: a row for every question and view, a column for every model. An answer that is there
    twice counts as it was given last: the folders of several runs are named after their numbers, which grow. The
    fingerprint of what the models were shown stands beside it, when all of them were shown the same. Replies without
    one are older than it: theirs is in the table already."""
    from open_models import MODELS

    rows = [json.loads(line) for path in sorted(folder.rglob("*.jsonl")) for line in _lines(path)]
    models = [model for model in MODELS if any(row["model"] == model for row in rows)]
    table: dict[tuple[str, str, str], dict[str, Any]] = defaultdict(dict)
    read: dict[tuple[str, str, str], dict[str, str]] = defaultdict(dict)
    earlier = {key: row.get("fingerprint", "") for key, row in stored().items()} if STORED.exists() else {}
    for row in rows:
        key = row["set"], row["id"], row["view"]
        table[key] |= {row["model"]: essence(row["set"], row["text"]), "tokens": row["shown"]}
        read[key][row["model"]] = row.get("fingerprint", earlier.get(key, ""))
    order = {(kind, view): place for place, (kind, view) in enumerate((kind, view) for kind in VIEWS for view in VIEWS[kind])}
    with open(STORED, "w", encoding="utf-8", newline="") as file:
        out = csv.writer(file, lineterminator="\n")
        out.writerow(["set", "id", "view", "tokens", "fingerprint", *models])
        for kind, number, view in sorted(table, key=lambda key: (order[key[0], VIEWS[key[0]][0]], hashed(key[1]), order[key[0], key[2]])):
            cells, prints = table[kind, number, view], set(read[kind, number, view].values())
            out.writerow([kind, number, view, cells["tokens"], prints.pop() if len(prints) == 1 else "", *(cells.get(model, NOT_ASKED) for model in models)])
    complete = {(row["model"], row["set"], row["id"], row["view"]): row["complete"] for row in rows}
    print(f"{len(complete)} answers of {len(models)} models, {list(complete.values()).count(False)} of them cut off")


# --- scoring ---------------------------------------------------------------------------------------------

def _number(text: str) -> float | None:
    """The number that a text consists of. A list of numbers is none."""
    found = re.fullmatch(r"[$€£]?\s*([-+]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d*)?(?:[eE][-+]?\d+)?)\s*%?", text.strip())
    try:
        return float(found[1].replace(",", "")) if found else None
    except ValueError:
        return None


def _plain(text: str) -> str:
    """A text without accents, brackets at its end, quotes around it and a full stop, as the authors of WikiTableQuestions compare it."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) != "Mn")
    text = re.sub("[‘’´`]", "'", re.sub("[“”]", '"', re.sub("[‐‑‒–—−]", "-", text))).strip()
    before = None
    while before != text:
        before = text
        text = re.sub(r"((?<!^)\[[^\]]*\]|\[\d+\]|[•♦†‡*#+])*$", "", text).strip()
        text = re.sub(r"(?<!^)( \([^)]*\))*$", "", text).strip()
        text = re.sub(r'^"([^"]*)"$', r"\1", text).strip()
    return " ".join(text.removesuffix(".").split()).casefold()


def same(given: str, right: str) -> bool:
    """The same words, or the same number. Half a percent is allowed, because a digest shows four digits, but a whole
    number of up to four digits has to be exact."""
    a, b = _number(given), _number(right)
    if a is not None and b is not None:
        return abs(a - b) <= (1e-9 if b == round(b) and abs(b) < 10000 else 0.005 * abs(b))
    words = [" ".join(re.sub(r"[^\w.+-]+", " ", _plain(text)).split()) for text in (given, right)]
    return words[0] == words[1] and bool(given.strip() or not right.strip())


def same_to_the_authors(given: str, right: str) -> bool:
    """The rule of InfiAgent-DABench: the same text, or the same number with all the decimals that the question asks for."""
    try:
        return given == right or abs(float(given) - float(right)) < 1e-6
    except ValueError:
        return False


def is_right(question: Question, answer: str, rule: Callable[[str, str], bool] = same) -> bool:
    """Whether an answer is right, and every part of it when the question asks for several."""
    if question.set == "tables":
        given = dict(re.findall(r"@(\w+)\[(.*?)\]", answer))
        return all(name in given and rule(given[name], value) for name, value in question.answer.items())
    if question.set == "series":
        return bool(answer == question.answer)
    a, b = _number(answer), _number(question.answer)
    return _plain(answer) == _plain(question.answer) or (a is not None and b is not None and abs(a - b) < 1e-6)


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask open models public questions about data.")
    sub = parser.add_subparsers(dest="command", required=True)
    asking = sub.add_parser("ask", help="ask one model on this machine")
    asking.add_argument("--model", required=True)
    asking.add_argument("--part", default="1/1", help="one of several parts of the questions, for example 1/8")
    asking.add_argument("--sets", default=",".join(VIEWS), help="sets of questions, separated by commas")
    asking.add_argument("--views", default="", help="views of the data, separated by commas (default: all)")
    asking.add_argument("--half", default="all", choices=("all", "development", "held_out"), help="only the questions about one half of the tables")
    asking.add_argument("--changed", action="store_true", help="only where the text to be shown is not the one to which the stored answers were given")
    asking.add_argument("--out", type=Path, default=Path("answers"), help="folder for the answers")
    asking.add_argument("--cache", type=Path, default=HERE / ".cache", help="folder for the questions and the models")
    sub.add_parser("collect", help="write answers.csv from the files of all parts").add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.command == "collect":
        collect(args.folder)
        return 0
    from run import fetch, half

    chosen = questions(lambda source: fetch(source, args.cache), args.sets.split(","))
    chosen = portion([q for q in chosen if args.half in ("all", half(q.source))], args.part)
    args.out.mkdir(parents=True, exist_ok=True)
    known = {key: row["fingerprint"] for key, row in stored().items()} if args.changed else {}
    ask(args.model, chosen, [v for v in args.views.split(",") if v], args.cache, args.out / f"{args.model}-{args.part.replace('/', '-of-')}.jsonl", known)
    return 0


if __name__ == "__main__":
    sys.exit(main())
