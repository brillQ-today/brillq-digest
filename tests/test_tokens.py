"""The budget in tokens: the estimate against counts of a real tokenizer, and digests that keep to it."""

import random
from datetime import datetime, timedelta

import pytest

from brillq_digest import digest_series, digest_table, digest_table_series, profile_series
from brillq_digest.cli import main
from brillq_digest.demo import orders_csv, traffic_series
from brillq_digest.series import render_several
from brillq_digest.tokens import count_tokens, name_some

VALUES, TIMES = traffic_series()
TEXTS = {  # and how many tokens they are for GPT-4o (o200k_base)
    "a table as CSV": (orders_csv(), 125272),
    "its digest": (digest_table(orders_csv(), budget=600, name="orders.csv"), 395),
    "a series as rows": ("\n".join(f"{t},{v}" for t, v in zip(TIMES, VALUES)), 28080),
    "a digest of a series": (digest_series(VALUES, TIMES, name="requests_per_hour"), 380),
    "prose": ("The quick brown fox jumps over the lazy dog, and nobody in the village was surprised.", 18),
}


@pytest.mark.parametrize("name", TEXTS)
def test_the_estimate_is_a_little_above_the_real_count(name):
    text, real = TEXTS[name]
    assert real <= count_tokens(text) <= 1.4 * real


def test_the_estimate_of_a_very_long_text_comes_from_its_first_part():
    assert count_tokens("12.5, " * 1_000_000) == pytest.approx(5_000_000, rel=0.01)


def wide(columns=40, rows=60):
    rng = random.Random(4)
    table = {f"measurement_{c}_mm": [round(rng.gauss(50, 9), 3) for _ in range(rows)] for c in range(columns)}
    return {"day": [datetime(2026, 1, 1) + timedelta(days=i) for i in range(rows)], "site": ["Oslo", "Bergen"] * (rows // 2), **table}


@pytest.mark.parametrize("budget", [100, 200, 400, 800, 3000])
def test_a_table_keeps_its_budget(budget):
    text = digest_table(wide(), budget=budget)
    assert 0.6 * budget < count_tokens(text) <= budget or budget == 3000
    assert ("more columns: " in text) == (budget < 3000)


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
    assert digest_series(*busy(), budget=1).count("\n") == 0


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
    assert name_some(["alpha", "beta", "gamma"], 4) == "alpha, beta, ..."
    assert name_some(["alpha", "beta"], 0) == "alpha, ..."
