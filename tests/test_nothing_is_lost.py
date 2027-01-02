"""Every value of the data has a place in the columns, whatever its fields are called and in whatever order they come."""

import itertools
import json
import random

import pytest

from brillq_digest import (
    digest_series,
    digest_table,
    digest_table_series,
    load_table,
    profile_table,
)
from brillq_digest.cli import main


def _shuffled(value, rng):
    if isinstance(value, dict):
        return dict(rng.sample([(name, _shuffled(inner, rng)) for name, inner in value.items()], len(value)))
    return value


def _leaves(value):
    return [leaf for inner in value.values() for leaf in _leaves(inner)] if isinstance(value, dict) else [value]


@pytest.mark.parametrize("text", ['{"price.tax": 30, "price": {"tax": 10}}', '{"price": {"tax": 10}, "price.tax": 30}'])
def test_a_field_with_a_dot_and_a_nested_field_of_the_same_name(text):
    wanted = {"price.tax": [10], '"price.tax"': [30]}
    assert load_table(text) == load_table(f"[{text}]") == load_table([json.loads(text)]) == load_table(json.loads(text)) == wanted
    assert "price.tax=10" in digest_table(text) and '"price.tax"=30' in digest_table(text)


def test_both_fields_in_different_rows():
    rows = [{"price.tax": 30}, {"price": {"tax": 10}}]
    assert load_table(rows) == {'"price.tax"': [30, None], "price.tax": [None, 10]}
    assert load_table(rows[::-1]) == {'"price.tax"': [None, 30], "price.tax": [10, None]}


def test_every_value_has_a_column_in_every_order_of_the_fields():
    rng = random.Random(7)

    def made(depth):
        return {rng.choice(["a", "b", "a.b", "b.a", "a.b.a", "", ".", '"a.b"', "a_2"]): made(depth - 1) if depth and rng.random() < 0.6
                else rng.randrange(10**9) for _ in range(rng.randint(1, 4))}

    for _ in range(300):
        rows = [made(3) for _ in range(rng.randint(1, 3))]
        columns = load_table(rows)
        kept = sorted(value for column in columns.values() for value in column if value is not None)
        assert kept == sorted(leaf for row in rows for leaf in _leaves(row))
        if len(rows) == 1:
            assert load_table([_shuffled(rows[0], rng)]) == columns == load_table(json.dumps(_shuffled(rows[0], rng)))


def test_the_same_name_twice_in_one_object():
    assert load_table('[{"a": 1, "a": 2}, {"a": 3}]') == {"a": [1, 3], "a_2": [2, None]}
    assert load_table('{"a": [1, 2], "a": [3, 4]}') == {"a": [1, 2], "a_2": [3, 4]}
    assert load_table([{1: "x", "1": "y"}]) == {"1": ["x"], "1_2": ["y"]} and load_table({1: [1], "1": [2]}) == {"1": [1], "1_2": [2]}


def test_an_empty_object_next_to_a_filled_one_is_no_field():
    assert load_table('[{"id": 1, "meta": {}}, {"id": 2, "meta": {"x": 5}}]') == {"id": [1, 2], "meta.x": [None, 5]}
    assert load_table('[{"id": 1, "meta": "-"}, {"id": 2, "meta": {"x": 5}}]') == {"id": [1, 2], "meta": ["-", None], "meta.x": [None, 5]}


@pytest.mark.parametrize("text,columns,rows", [
    ('{"a": [], "b": []}', {"a": [], "b": []}, 0), ('{"a": [1, 2], "b": []}', {"a": [1, 2], "b": []}, 2), ('[["a", "b"]]', {"a": [], "b": []}, 0),
    ('[["a", "b"], [], [1, 2]]', {"a": [1], "b": [2]}, 1), ("a,b\n1,2\n   \n\n3,4\n", {"a": ["1", "3"], "b": ["2", "4"]}, 2),
    ("a,b\n", {"a": [], "b": []}, 0), ("a\n1\n   \n2\n", {"a": ["1", "", "2"]}, 3)])
def test_no_row_is_made_up(text, columns, rows):
    assert load_table(text) == columns and profile_table(text)["rows"] == rows
    assert digest_table(text).startswith(f"Table: {rows} row{'s' * (rows != 1)} x {len(columns)} column{'s' * (len(columns) != 1)}.")


def test_empty_columns_beside_filled_ones_are_told_as_empty():
    assert "- b (empty)" in digest_table({"a": [1, 2, 3], "b": []}) and "- b (empty)" in digest_table('{"a": [1, 2], "b": []}')


def test_columns_of_a_data_frame_with_the_same_name():
    class Column(list):
        def tolist(self):
            return list(self)

        to_pylist = to_list = tolist
        name = "x"

    class Pandas:
        columns, to_dict = ("x", "x", ("price", "tax")), None

        class iloc:
            def __class_getitem__(cls, at):
                return Column([at[1], 7])

    class Polars:
        def get_columns(self):
            return [Column([1, 2])]

    class Arrow:
        column_names, to_pydict = ["x", "x"], None

        def column(self, at):
            return Column([at, 7])

    assert load_table(Pandas()) == {"x": [0, 7], "x_2": [1, 7], "price.tax": [2, 7]}
    assert load_table(Polars()) == {"x": [1, 2]} and load_table(Arrow()) == {"x": [0, 7], "x_2": [1, 7]}


@pytest.mark.parametrize("library", ["pandas", "polars", "pyarrow"])
def test_data_frames(library):
    frames = pytest.importorskip(library)
    frame = getattr(frames, "DataFrame", getattr(frames, "table", None))({"x": [1, 2], "name": ["a", "b"]})
    assert load_table(frame) == {"x": [1, 2], "name": ["a", "b"]}


ANSWER = json.dumps({"station": {"city": "Kraków", "unit": "kWh"}, "next": None, "errors": [], "total": 24,
                     "readings": [{"at": f"2026-01-01T{hour:02}:00", "load": hour * 1.5} for hour in range(24)]})


def test_fields_next_to_the_rows_are_told(tmp_path, capsys):
    said = "Next to the rows: station.city=Kraków, station.unit=kWh, total=24."
    assert list(load_table(ANSWER)) == ["at", "load"] and load_table(load_table(ANSWER)).beside["total"] == 24
    assert digest_table(ANSWER).split("\n")[1] == said and digest_table(ANSWER, budget=60).count("station.city=Kraków") == 0
    assert digest_table_series(ANSWER, "at").startswith(f"{said}\n\nSeries load: 24 points")
    assert profile_table(ANSWER)["beside"] == {"station.city": "Kraków", "station.unit": "kWh", "total": 24}
    path = tmp_path / "answer.json"
    path.write_text(ANSWER, encoding="utf-8")
    assert main(["table", str(path)]) == 0 and said in capsys.readouterr().out
    assert main(["series", str(path), "--time", "at"]) == 0 and said in capsys.readouterr().out


def test_comments_above_the_header_are_told():
    text = "# exported by a telescope.\n#\n# units: m, s\n\nstar,mass\nA,1.5\nB,2.5\n"
    assert digest_table(text).split("\n")[1] == "Above the header: exported by a telescope; units: m, s."
    assert profile_table(text)["comment"] == "exported by a telescope; units: m, s" and profile_table("a\n1\n")["comment"] == ""
    long = digest_table("# " + "a licence of many words " * 90 + "\nstar,mass\nA,1.5\nB,2.5\n").split("\n")[1]
    assert long.startswith("Above the header: a licence of many words") and long.endswith("...") and len(long) < 600


def test_a_straight_line_has_no_anomalies():
    for slope, start in itertools.product((1.5, 0.1, -7.3, 1e-4), (0, 1e4, -3.3)):
        text = digest_series([start + slope * hour for hour in range(24)])
        assert "Anomalies: none" in text and "Level shifts" not in text
