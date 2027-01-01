"""The budget in tokens: the estimate against counts of a real tokenizer, digests that keep to it whatever the
names in the data are, and a signal when even the shortest digest cannot."""

import random
import warnings
from datetime import datetime, timedelta

import pytest

from brillq_digest import (
    BudgetWarning,
    count_tokens,
    digest_series,
    digest_table,
    digest_table_series,
    profile_series,
)
from brillq_digest.cli import main
from brillq_digest.demo import orders_csv, traffic_series
from brillq_digest.series import render_several
from brillq_digest.tokens import NAME_LENGTH, NAME_TOKENS, call, name_some, shorten

VALUES, TIMES = traffic_series()
TEXTS = {  # and how many tokens they are for GPT-4o (o200k_base)
    "a table as CSV": (orders_csv(), 125272),
    "its digest": (digest_table(orders_csv(), budget=600, name="orders.csv"), 395),
    "a series as rows": ("\n".join(f"{t},{v}" for t, v in zip(TIMES, VALUES)), 28080),
    "a digest of a series": (digest_series(VALUES, TIMES, name="requests_per_hour"), 380),
    "prose": ("The quick brown fox jumps over the lazy dog, and nobody in the village was surprised.", 18),
    "signs outside ASCII": ("\u2192 \u2022 \u2013 \u2014 \u2026 \u2265 \u2264 \u20ac \u00a3 \u00a5", 10),
}
NAMES = {  # the same for names as programs write them, which tokenizers cut in unexpected places
    "quarterly_revenue_by_region_and_product_line": 9, "__init__ a__b__c__d __all__": 13, "1_2_1_2_1_2_1_2": 15, "Volume_Volume_Volume": 7,
    "GDP_PPP_USD_2024": 8, "rownames_rownames": 5, "Sepal.Length_Sepal.Length": 7, "agvhd_agvhd_agvhd": 9, "bill_length_mm": 3,
}


@pytest.mark.parametrize("name", TEXTS)
def test_the_estimate_is_a_little_above_the_real_count(name):
    text, real = TEXTS[name]
    assert real <= count_tokens(text) <= 1.4 * real


def test_the_estimate_of_names_is_a_little_above_the_real_count_too():
    assert all(0.5 * real <= count_tokens(name) <= 2 * real for name, real in NAMES.items())
    assert sum(NAMES.values()) <= sum(map(count_tokens, NAMES)) <= 1.2 * sum(NAMES.values())


def test_the_estimate_of_a_very_long_text_comes_from_its_first_part():
    assert count_tokens("12.5, " * 1_000_000) == pytest.approx(5_000_000, rel=0.01)


def wide(columns=40, rows=60):
    rng = random.Random(4)
    table = {f"measurement_{c}_mm": [round(rng.gauss(50, 9), 3) for _ in range(rows)] for c in range(columns)}
    return {"day": [datetime(2026, 1, 1) + timedelta(days=i) for i in range(rows)], "site": ["Oslo", "Bergen"] * (rows // 2), **table}


@pytest.mark.parametrize("budget", [100, 200, 400, 800, 3000, 9000])
def test_a_table_keeps_its_budget(budget):
    text = digest_table(wide(), budget=budget)
    assert 0.6 * budget < count_tokens(text) <= budget
    assert ("more columns: " in text) == (budget <= 3000)


def test_a_heading_is_not_left_without_its_first_line():
    table = {"a": [float(i) for i in range(30)], "b": [2.0 * i for i in range(30)]}
    for budget in range(40, 260, 3):
        assert not digest_table(table, budget=budget).endswith("Relationships:")


def busy():
    """The traffic of the demo, with nine spikes in it."""
    values = list(VALUES)
    for number in range(9):
        values[100 + 240 * number] = 1000 + number
    return values, TIMES


def test_a_smaller_budget_shortens_lists_before_it_drops_a_finding():
    seen = []
    for budget in (1000, 440, 400, 360, 300, 250, 220):
        text = digest_series(*busy(), name="load", budget=budget)
        assert count_tokens(text) <= budget
        assert "Seasonality: " in text and "Level shifts: " in text and "Anomalies: " in text
        points = [int(line.split("(")[1].split(" ")[0]) for line in text.split("\n") if line.startswith("Shape")]
        seen.append((sum(points), text.count("(z "), "Recent: " in text, "median" in text))
    assert seen == [(12, 6, True, True), (7, 6, True, True), (4, 6, True, True), (0, 6, True, True),
                    (0, 3, True, True), (0, 3, False, True), (0, 1, False, False)]
    with pytest.warns(BudgetWarning, match="more than the budget of 1$"):
        assert digest_series(*busy(), budget=1) == "Series s...: 2,160 points."


def test_several_series_share_one_budget(tmp_path, capsys):
    for budget in (150, 800, 2000):
        text = digest_table_series(wide(), "day", budget=budget)
        told = text.count("Series measurement_")
        assert count_tokens(text) <= budget and told == max(1, budget // 200) and f"{40 - told} more columns: " in text
    assert "more columns" not in render_several([profile_series([1, 2, 3])])
    path = tmp_path / "wide.csv"
    path.write_text("\n".join(",".join(f"c{i}" if r == 0 else str(r * i % 7) for i in range(12)) for r in range(30)), encoding="utf-8")
    assert main(["series", str(path)]) == 0
    assert count_tokens(capsys.readouterr().out) <= 800


def test_names_that_do_not_fit_become_dots():
    assert name_some(["alpha", "beta", "gamma"], 100) == "alpha, beta, gamma"
    assert name_some(["alpha", "beta", "gamma"], 5) == "alpha, beta, ..."
    assert name_some(["alpha", "beta", "gamma"], 4) == "alpha, ..."
    assert name_some(["alpha", "beta"], 2) == name_some([], 9) == ""
    for room in range(3, 40):
        assert count_tokens(name_some([f"column_{n}" for n in range(30)], room)) <= room


LONG = {  # names as programs write them, hundreds of characters long
    "words": "quarterly_revenue_by_region_and_product_line_" * 12,
    "a path": "/srv/exports/2026/12/31/warehouse/finance/quarterly/" * 9 + "orders.csv",
    "a hash": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08" * 8,
    "signs": "\u2192\u2605\U0001f600" * 150,
    "line breaks": "revenue\nby\r\nregion\tand line " * 20,
    "another alphabet": "\u0432\u044b\u0440\u0443\u0447\u043a\u0430 \u043f\u043e \u0440\u0435\u0433\u0438\u043e\u043d\u0430\u043c " * 30,
}
BUDGETS = [40, 60, 100, 200, 400, 800]


def kept(text, budget):
    """The text, when it is within its budget and no name broke a line of it."""
    assert count_tokens(text) <= budget
    assert all(line.startswith(("- ", "Columns:", "Relationships:", "Example (")) for line in text.split("\n")[1:])
    return text


@pytest.mark.parametrize("budget", BUDGETS)
@pytest.mark.parametrize("kind", LONG)
def test_the_name_of_a_table_is_part_of_its_budget(kind, budget):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        text = kept(digest_table(wide(), budget=budget, name=LONG[kind]), budget)
        assert ": 60 rows x 42 columns." in text.split("\n")[0] and "..." in text.split(": 60 rows")[0]
        assert count_tokens(digest_series(VALUES, TIMES, name=LONG[kind], budget=budget)) <= budget
        assert ": empty." in kept(digest_table([], budget=budget, name=LONG[kind]), budget)
        assert count_tokens(digest_series([None], name=LONG[kind], budget=budget)) <= budget


@pytest.mark.parametrize("budget", BUDGETS)
@pytest.mark.parametrize("kind", LONG)
def test_the_names_of_columns_are_part_of_the_budget(kind, budget):
    table = {f"{LONG[kind]} {c}": values for c, values in enumerate(wide().values())}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert "42 columns" in kept(digest_table(table, budget=budget), budget)
        assert "39 more columns" in digest_table_series(table, f"{LONG[kind]} 0", budget=min(budget, 399))
        assert count_tokens(digest_table_series(table, f"{LONG[kind]} 0", budget=budget)) <= budget
        few = {f"{LONG[kind]} day": wide()["day"], f"{LONG[kind]} site": wide()["site"],
               f"{LONG[kind]} height": [30 * (i % 2) + i % 7 + 0.5 for i in range(60)]}
        text = kept(digest_table(few, budget=budget), budget)
    if budget == 800:
        assert "Example (first row): " in text and text.count("\n- ") == 4 and " explains " in text


def test_a_long_name_keeps_its_two_ends():
    assert shorten("orders.csv") == "orders.csv" and shorten(" two\nlines ") == "two lines"
    short = shorten("customer_lifetime_value_in_euros_before_tax_of_the_region_north")
    assert short.startswith("customer_lifetime_value_in_euros") and "..." in short and short.endswith("region_north")
    for name in LONG.values():
        assert len(shorten(name)) <= NAME_LENGTH and count_tokens(shorten(name)) <= NAME_TOKENS
        assert count_tokens(shorten(name, 5)) <= 5
    assert shorten("abcdef", 0) == "a..."


def test_names_that_look_the_same_when_they_are_short_get_their_number():
    middle = [f"{'sensor reading ' * 5}{n}{' of the northern station' * 3}" for n in range(3)]
    told = call(["plain", *middle])
    assert told["plain"] == "plain" and [told[name].rpartition(" ")[2] for name in middle] == ["#2", "#3", "#4"]
    text = digest_table({name: [i * (n + 1.5) for i in range(20)] for n, name in enumerate(middle)})
    assert all(f"{told_} #{n} (numeric)" in text for n, told_ in enumerate([shorten(m) for m in middle], 1))
    assert " #1 and sensor reading" in text and "(highest sensor reading" in text


def test_a_budget_that_cannot_be_kept_is_signalled(tmp_path, capsys):
    def warned(ask, budget):
        with pytest.warns(BudgetWarning) as told:
            text = ask()
        assert len(told) == 1 and told[0].filename == __file__  # the line of the caller
        assert str(told[0].message) == (
            f"the shortest digest takes about {count_tokens(text)} tokens, more than the budget of {budget}")
        return text

    assert warned(lambda: digest_table(wide(), budget=5, name=LONG["words"]), 5) == "q...: 60 rows x 42 columns."
    assert warned(lambda: digest_table(wide(), budget=0), 0) == "T...: 60 rows x 42 columns."
    assert warned(lambda: digest_table([], budget=2), 2) == "T...: empty."
    assert warned(lambda: digest_series([None], budget=3), 3) == "Series s...: no numeric values."
    assert warned(lambda: render_several([], 1), 1) == "No numeric columns to describe."
    assert "39 more columns" in warned(lambda: digest_table_series(wide(), "day", budget=9), 9)

    path = tmp_path / "orders.csv"
    path.write_text(orders_csv(200), encoding="utf-8")
    assert main(["table", str(path), "--budget", "60"]) == 0
    assert capsys.readouterr().err == ""
    for command in ("table", "series"):
        assert main([command, str(path), "--budget", "4"]) == 1
        said = capsys.readouterr()
        assert said.out.count(":") and "the shortest digest takes about" in said.err and "the budget of 4" in said.err
        assert main([command, str(path), "--budget", "4", "--json"]) == 0
        assert capsys.readouterr().err == ""
