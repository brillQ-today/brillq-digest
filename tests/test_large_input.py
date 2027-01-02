"""Odd cells and thousands of columns with one name: they are read as short ones are, and it comes soon."""

from __future__ import annotations

import random
import time

import pytest

from brillq_digest import digest_table, load_table
from brillq_digest.load import _free_names
from brillq_digest.notation import read_numbers, unit_of


def soon(work):
    """What ``work`` returns. If a text could be read in many ways at once, this would take minutes or never end."""
    began = time.perf_counter()
    result = work()
    assert time.perf_counter() - began < 30
    return result


@pytest.mark.parametrize("cell", [
    "1 m" + "\u00b2" * 50 + " 1", "1 m" + "\u00b2\u00b3" * 25 + "!", "1" + " " * 56 + "!", "1" + " " * 28 + "m" + " " * 28 + "!", " " * 56 + "1!", "-" + " " * 28 + "$" + " " * 27 + "1",
    "1 " + "m " * 28 + "1", "1 " + "m/" * 28 + "!", "1" + "\u00a0" * 50 + "1 x!", "(" + "1 " * 28 + "!", "1" + ",1" * 28 + "!", "1" + "'" * 57 + "1", "%" * 58 + "1", "1 " + "m2" * 28 + "3"], ids=ascii)
def test_a_cell_that_is_no_number_is_soon_found_to_be_none(cell):
    assert soon(lambda: read_numbers([cell, "12", "7"])).values == [None, 12, 7]


def test_a_row_of_blanks_says_no_more_than_one():
    cells = ["12 m\u00b2", "- 12 m\u00b3", "$ 12 ", "12 % ", "( 12 kWh/m\u00b2 )", "( $ 12 )", "- \u20ac 1.234,50", "1.234,50 \u20ac -", "% 12,5", "\u2212 3,5 \u00b0C", "12 Mio. \u20ac", "kr. 7", "5 m2", "5 CO2 kg", "-"]
    for cell in cells:
        plain = read_numbers([cell])
        for blanks in ("  ", " " * 12, "\u00a0", "\u202f", "\u00a0 \u00a0"):
            read = read_numbers([cell.replace(" ", blanks)])
            assert (read.values, read.unit, read.bracketed) == (plain.values, plain.unit, plain.bracketed), (cell, blanks)
    assert [read_numbers([cell]).values[0] for cell in cells] == [12, -12, 12, 12, None, -12, -1234.5, -1234.5, 12.5, -3.5, 12, 7, 5, 5, None]
    assert [read_numbers([cell]).unit for cell in cells[:2]] == [unit_of(unit) for unit in ("m\u00b2", "[ m\u00b3 ]")] == ["m\u00b2", "m\u00b3"]


def test_columns_with_one_name_get_numbers_without_a_search_from_the_start():
    class Counted(set):
        asked = 0

        def __contains__(self, name):
            self.asked += 1
            return super().__contains__(name)

    taken = Counted({"x", "x_3", "y", "y_2"})
    free = _free_names(taken)
    assert [free(name) for name in ("x", "x", "y", "x", "y")] == ["x_2", "x_4", "y_3", "x_5", "y_4"]
    taken.asked = 0
    assert [free("x") for _ in range(5_000)][-1] == "x_5005"
    assert taken.asked == 5_000  # and not 12 million


def test_thousands_of_columns_with_one_name_all_stay():
    names = ["a"] * 3_000 + ["a_2", "b"]
    random.Random(1).shuffle(names)
    row = [str(number) for number in range(len(names))]
    table = soon(lambda: load_table([names, row, row]))
    assert sorted(int(values[0]) for values in table.values()) == list(range(len(names)))
    assert table["b"] == [str(names.index("b"))] * 2 and table["a_2"] == [str(names.index("a_2"))] * 2
    assert "columns" in soon(lambda: digest_table([names[:400], row[:400], row[:400]]))
