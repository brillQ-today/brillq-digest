<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/result-dark.svg">
    <img src="docs/result-light.svg" alt="Three months of hourly traffic with its spike, its step up and its daily rhythm written on the curve" width="100%">
  </picture>
</p>

<h1 align="center">brillQ Digest</h1>

<p align="center"><b>A 125,000-token table in under 500 tokens, with every number computed, not guessed.</b></p>

<p align="center">
  <a href="https://github.com/brillQ-today/brillq-digest/actions/workflows/ci.yml"><img alt="Status of the tests on Linux, macOS and Windows" src="https://img.shields.io/github/actions/workflow/status/brillQ-today/brillq-digest/ci.yml?branch=main&style=flat-square&labelColor=2A2F35&logo=github&logoColor=white&label=tests%20on%20Linux%20%C2%B7%20macOS%20%C2%B7%20Windows"></a>
  <a href="https://github.com/brillQ-today/brillq-digest/tree/coverage"><img alt="Share of the code that the tests run" src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FbrillQ-today%2Fbrillq-digest%2Fcoverage%2Fbadge.json&style=flat-square&labelColor=2A2F35"></a>
  <a href="validation/README.md"><img alt="Status of the measurement on data made by others" src="https://img.shields.io/github/actions/workflow/status/brillQ-today/brillq-digest/validation.yml?branch=main&style=flat-square&labelColor=2A2F35&logo=github&logoColor=white&label=measured%20on%20data%20of%20others"></a>
  <br>
  <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/python-3.10%2B-C9971C?style=flat-square&labelColor=2A2F35&logo=python&logoColor=white">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-C9971C?style=flat-square&labelColor=2A2F35">
  <img alt="numbers: computed, not guessed" src="https://img.shields.io/badge/numbers-computed%2C%20not%20guessed-C9971C?style=flat-square&labelColor=2A2F35">
  <a href="LICENSE"><img alt="Licence: Apache 2.0" src="https://img.shields.io/badge/licence-Apache%202.0-C9971C?style=flat-square&labelColor=2A2F35"></a>
</p>

<p align="center">
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-every-result-is-a-picture">Pictures and reports</a> ·
  <a href="#-side-by-side">Side by side</a> ·
  <a href="#-measured-on-data-made-by-others">Measured</a> ·
  <a href="#-usage">Usage</a> ·
  <a href="#-the-brillq-family">The brillQ family</a>
</p>

<table>
  <tr>
    <td width="50%" valign="top"><b>🧮 Computed, not guessed</b><br>Ranges, quantiles, categories, correlations and outliers, worked out in code.</td>
    <td width="50%" valign="top"><b>📈 Reads time series</b><br>Trend, season, sudden shifts and anomalies, with the moment each one happened.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><b>📏 Fits your token budget</b><br>You set the size, names included; the least important facts go first.</td>
    <td width="50%" valign="top"><b>🔌 Takes what you have</b><br>CSV, JSON, rows, columns or a data frame of pandas, Polars or Arrow. Nothing to configure.</td>
  </tr>
</table>

## 🚀 Quick start

```bash
pip install git+https://github.com/brillQ-today/brillq-digest
brillq-digest demo
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/demo-dark.svg">
    <img src="docs/demo-light.svg" alt="brillq-digest demo: the command is typed, then its real output appears" width="100%">
  </picture>
</p>

The demo runs in about a second on built-in sample data, with no API key, no network and no configuration, and the animation shows its real output. The data is made up and generated on the spot; every number in the digests is computed from it. If the command is not found, `python -m brillq_digest demo` does the same.

## 🎨 Every result is a picture

`--report FILE` saves the result as a page you can send to anyone: the animated picture first, then the details in tables. It is one file that works offline, runs no scripts, loads nothing and follows the light or dark setting of the reader. A name ending in `.svg` saves the picture alone, ready for a README or a pull request.

```bash
brillq-digest table orders.csv --report orders.html
brillq-digest demo --report demo.html
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/more-dark.svg">
    <img src="docs/more-light.svg" alt="5,000 orders, column by column, and what the model has to read before and after." width="100%">
  </picture>
</p>

<p align="center"><sub>5,000 orders, column by column, and what the model has to read before and after. Both pictures on this page are drawn by the tool from a real result.</sub></p>

## 🆚 Side by side

| | Pasting the rows | `describe()` of a data frame | brillQ Digest |
|---|:---:|:---:|:---:|
| Fits any table into the prompt | — | ✅ | ✅ |
| Numbers are computed | — | ✅ | ✅ |
| Shares of categories, dates, identifiers | the model counts | in part | ✅ |
| Correlations and which group explains what | — | — | ✅ |
| Trend, season, shifts and anomalies | — | — | ✅ |
| Fits a token budget you choose | — | — | ✅ |
| Written for a language model | — | — | ✅ |

## 📏 Measured on data made by others

<p align="center">
  <picture>
    <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcset="docs/measured-phone-dark.svg">
    <source media="(max-width: 700px)" srcset="docs/measured-phone-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="docs/measured-dark.svg">
    <img src="docs/measured-light.svg" alt="64,416 of 64,454 figures about public tables are right. Figures that are right (checked with pandas, SciPy and statsmodels, for 486 public tables): brillQ Digest 99.9%. Right rhythm named (225 hourly series that repeat every day or week): brillQ Digest 95.6%, highest autocorrelation peak 92.9%. Rhythm named where there is none (261 yearly series): brillQ Digest 2.7%, highest autocorrelation peak 27.2%. Unusual stretches told (61 that people marked in 34 series): brillQ Digest 63.9%, 3 standard deviations 63.9%. Mostly missed: lasting changes. Most people marked one in 20 of 25 series, and Digest names one in 3." width="100%">
  </picture>
</p>

Every figure that brillQ Digest prints about 486 public tables, from [seaborn](https://github.com/mwaskom/seaborn-data), [Vega](https://github.com/vega/vega-datasets) and [R packages](https://github.com/vincentarelbundock/Rdatasets), was computed a second time with pandas, SciPy and statsmodels. The series come from the [M4 competition](https://github.com/Mcompetitions/M4-methods), [Numenta](https://github.com/numenta/NAB) and the [Alan Turing Institute](https://github.com/alan-turing-institute/TCPD), with marks that people made.

- **The figures are right, and they fit.** 64,416 of 64,454 agree in every printed digit. The 38 others come from three files in which `-` or `?` stands in a cell: a gap for Digest, a word for pandas. Every text keeps to a budget of 200, 400 or 800 tokens, counted with the tokenizer of GPT-4o. With names of 300 characters for the table and every column, all but one still do.
- **A rhythm is found, and rarely made up.** The day or the week is named in 95.6% of the hourly series. Yearly series have no rhythm, and 2.7% get one by mistake. The highest peak of the autocorrelation gives one to 27.2%.
- **What it misses.** Of the unusual stretches that people marked it tells 63.9%, as many as a rule of three standard deviations. Lasting changes are mostly missed: people see more than the rule does, so look at the curve too. More in [validation/README.md](validation/README.md).

brillQ ran the measurement; the data, the labels and the reference tools are the work of others. [GitHub repeats it](https://github.com/brillQ-today/brillq-digest/actions/workflows/validation.yml) after every change of the code, and so can you: `python validation/run.py --check`. If you try the library on data of your own, [tell us what came out](https://github.com/brillQ-today/brillq-digest/issues/new?template=2-measurement.yml), good or bad.

## 💡 In plain words

Pasting data into a prompt fails twice. Large data does not fit, or costs a fortune in tokens, and data that fits is read badly: models miscount, average in their head, overlook the one outlier and cannot see a weekly pattern in thousands of numbers.

brillQ Digest does the reading in code. It computes what an analyst would look at first (types, ranges, distributions, categories, correlations, trends, seasonality, sudden shifts and outliers) and writes it as short, plain text that fits a token budget you choose. A table of about 125,000 tokens becomes a description of a few hundred, and every number in it is calculated from the data, not guessed by the model.

Use it whenever an agent has to reason about a CSV file, a data frame or a time series.

## ✨ What it does

What a digest contains:

- 📋 **tables:** type of every column, missing values, distribution (quantiles, mean, standard deviation, outliers, skew, zeros), categories and their shares, date ranges and their regularity, correlations with the strong ones first, which category explains a numeric column, duplicate rows, and typical and extreme example rows;
- 📈 **time series:** level, robust trend, seasonality, level shifts, anomalies, gaps, recent change and the shape of the curve as a dozen key points.

Every number in the digest is calculated from the data. The text fits a token budget you set, dropping the least important parts first. The budget covers the whole text, with its first line and every name in it. Names of tables and columns that are too long keep their beginning and their end. If not even the shortest digest fits, you hear about it: a `BudgetWarning` in Python, exit code 1 on the command line.

## 🧪 Example

A 5,000-row CSV of orders (199 KB, about 125,000 tokens) becomes about 400 tokens:

```text
orders.csv: 5,000 rows x 7 columns.
Columns:
- order_id (identifier, 5000 unique)
- date (date/time): 2025-01-01 to 2025-03-25, 84 distinct values, about 60 rows each
- region (category, 4 values): East 25%, West 25%, North 25%, South 25%
- units (integer): min 1, p25 10, median 20, p75 30, max 40, mean 20.24, std 11.51
- unit_price (numeric): only 3 values: 19.9 (33%), 24.9 (33%), 29.9 (33%), mean 24.9, std 4.08
- discount_pct (integer): only 3 values: 0 (60%), 5 (20%), 10 (20%), mean 2.963, std 3.981; 60% zeros, right-skewed
- revenue (numeric): min 17.91, p25 239.2, median 473.1, p75 710.1, max 1196, mean 489.5, std 294.9
Relationships:
- units and revenue: r = 0.95 (strong positive)
- other correlations: unit_price with revenue 0.28, discount_pct 0.00; discount_pct with revenue -0.07; units with unit_price 0.01, discount_pct 0.00
Example (first row): order_id=A100000, date=2025-01-01, region=North, units=21, unit_price=19.9, discount_pct=5, revenue=397.0
Example (highest discount_pct): order_id=A104999, date=2025-03-25, region=North, units=17, unit_price=29.9, discount_pct=10, revenue=457.47
```

Three months of hourly traffic (2,160 points, about 28,000 tokens as raw rows) in fewer than 400 tokens:

```text
Series requests_per_hour: 2,160 points, 2025-01-01 to 2025-03-31 23:00, every hour.
Level: mean 496.2, median 497.5, std 82.58; min 320 at 2025-01-03; max 1290 at 2025-01-26 11:00; first 341, last 530.
Trend: rising (robust slope 2.089 per day, last tenth vs first tenth +36.4%).
Seasonality: repeats every 24 points (one day), autocorrelation 0.94.
Level shifts: at 2025-02-24 04:00 482.1 -> 541.4.
Anomalies: 2025-01-26 11:00 1290 (z +62.0).
Recent: last 216 points mean 578.3 vs 566.8 before (+2.0%).
Shape of the rolling median (12 key points): 2025-01-01 443, 2025-01-01 17:00 401, 2025-01-08 19:00 451, 2025-01-10 18:00 415, 2025-02-07 20:00 489, 2025-02-10 08:00 454, 2025-02-21 16:00 467, 2025-02-24 20:00 560, 2025-03-09 17:00 540, 2025-03-23 20:00 589, 2025-03-26 16:00 560, 2025-03-31 23:00 608.
```

Both examples use the made-up data of the built-in demo (`brillq_digest.demo.orders_csv()` and `traffic_series()`), so they can be reproduced exactly.

## 📦 Install

```bash
pip install git+https://github.com/brillQ-today/brillq-digest
```

Python 3.10 or newer, no dependencies. Data frames of pandas, Polars and Arrow are accepted but not required.

Run `brillq-digest` without arguments for an overview and `brillq-digest --help` for every option. Output is coloured on a terminal (set `NO_COLOR=1` to switch that off). Wrong input gets a one-line message and exit code 2, not a traceback.

## 📖 Usage

```python
from brillq_digest import digest_series, digest_table, digest_table_series

prompt_part = digest_table("orders.csv", budget=600)              # path or text, CSV or JSON
prompt_part = digest_table(rows, budget=600)                       # list of dicts, dict of columns, DataFrame
prompt_part = digest_series(values, timestamps, name="requests", budget=300)
prompt_part = digest_table_series("traffic.csv", time_column="time", budget=900)

from brillq_digest import profile_table, profile_series            # the same facts as a dict
from brillq_digest import count_tokens                             # the estimate that the budget is measured with
```

Command line:

```bash
brillq-digest table orders.csv --budget 600
brillq-digest series traffic.csv --time time --value requests --budget 300
brillq-digest table orders.csv --json
curl -s https://api.example.com/orders | brillq-digest table -
```

A digest that is longer than its budget is printed with a warning, and the exit code is 1.

JSON may be a list of objects or of lists, JSON Lines, an object of columns, or an answer that holds one list of objects next to other fields, as APIs send it.

**No value gets lost on the way.** Fields of nested objects get names such as `customer.city`. If the data also has a field that is itself called `customer.city`, that one is written with quotation marks, `"customer.city"`, in whatever order the two come. A name that is used twice gets a number. What stands next to the rows of a JSON answer, such as a station or a unit, and the comments above the header of a CSV file are told in a line of their own.

## 🧮 How the numbers are found

- **Column types** are detected per column: numbers in English (`1,234.5`) or Polish (`1 234,5`) notation, dates in ISO and common day and month orders, yes or no values, categories, identifiers and free text. Values such as `NA`, `null` or `-` count as missing; in a column of words `none` is a word like any other. Comment lines (`#`) above the header of a CSV file are no rows. A column is read with one order of day and month; when every date fits both, the day comes first. Dates with different time zones are given in UTC. Infinite values are counted and left out of the statistics.
- **Outliers** in tables lie more than three interquartile ranges beyond the quartiles.
- **Trend** is the Theil-Sen slope, the median of the slopes between all pairs of points, which outliers do not pull.
- **Seasonality** is the strongest autocorrelation peak after removing the linear trend, tried at the natural periods of the time step (day and week for hourly data, week, month and year for daily data). The curve has to dip and rise again, so neighbours that are alike are not taken for a rhythm.
- **Level shifts** compare the median of a window after each point with the median of the window before it, on data with the seasonal pattern removed and extreme values clipped. The window is a twentieth of the series, at least one period and ten points; a jump counts when it is far beyond the typical difference.
- **Anomalies** are points at least five robust standard deviations away from the median of the points around them, a tenth of the series, without the trend and the seasonal pattern. What nine of ten points stay within counts as usual. Neighbouring points are one event, told by the farthest of them.
- **Shape** keeps the points of the rolling median that best preserve the curve (Ramer-Douglas-Peucker).
- **Group effects** report when a category explains at least 10% of the variance of a numeric column, also after allowing for the number of categories.

- **Tokens** are estimated by cutting the text about as tokenizers do, rather a few too many than too few. A digest has about two characters per token, prose about four, so a fixed number of characters would not do. The estimate follows the tokenizers of OpenAI. Models that read every digit as a token of its own, such as Gemma, Qwen and Ministral, can need a quarter more, so leave them some room.

## 🤖 Agent Skill

`skills/brillq-digest/SKILL.md` teaches an agent to digest data files before reasoning about them instead of reading raw rows. Copy the folder into your agent's skills directory.

## ⚠️ Limitations

- One table at a time; joins and pivots are up to you.
- Columns with mixed types are described by their dominant type.
- In a series that grows many times over, ordinary swings near its end can look unusual. Digest the logarithm of such values.
- Seasonality without a time column is searched up to a period of 400 points, in series longer than 3,000 points on the latest 3,000.

## 🧰 The brillQ family

Ten small tools for people who build with AI agents. Each works on its own, has no dependencies and shows its result as a picture.

| | |
|---|---|
| [brillQ Playbook](https://github.com/brillQ-today/brillq-playbook) | ten skills that teach coding agents to build agent systems |
| [brillQ Probe](https://github.com/brillQ-today/brillq-probe) | an MCP server seen the way an agent sees it |
| [brillQ Schema](https://github.com/brillQ-today/brillq-schema) | one JSON Schema for every model provider |
| **brillQ Digest** | tables and time series in a few hundred tokens |
| [brillQ Patch](https://github.com/brillQ-today/brillq-patch) | applies the patches models actually write |
| [brillQ Flow](https://github.com/brillQ-today/brillq-flow) | holds back tool calls that prompt injection may have caused |
| [brillQ Ledger](https://github.com/brillQ-today/brillq-ledger) | approvals, exactly-once actions and budgets |
| [brillQ Fuse](https://github.com/brillQ-today/brillq-fuse) | a circuit breaker for runs that loop or overspend |
| [brillQ Signal](https://github.com/brillQ-today/brillq-signal) | checks agent traces against the OpenTelemetry conventions |
| [brillQ Culprit](https://github.com/brillQ-today/brillq-culprit) | finds the step that broke a failed run |

## 🤝 Quality, security and contributions

| | |
|---|---|
| **Tests** | [run on GitHub](https://github.com/brillQ-today/brillq-digest/actions/workflows/ci.yml) after every change and every week: Linux with Python 3.10 to 3.15, Windows and macOS with Python 3.13, together with checks of types and style |
| **The family** | [one agent that uses all ten](https://github.com/brillQ-today/brillQ-today/tree/main/integration): after every push this library [runs together with the nine others](https://github.com/brillQ-today/brillq-digest/actions/workflows/family.yml) |
| **Coverage** | [a public page](https://github.com/brillQ-today/brillq-digest/tree/coverage) shows for every file which lines and branches the tests run |
| **Validation** | [validation/](validation/README.md): the library measured on data and labels made by others, with what it misses; [repeated on GitHub](https://github.com/brillQ-today/brillq-digest/actions/workflows/validation.yml) after every change of the code |
| **Security** | [SECURITY.md](SECURITY.md): what the library touches, its known limits, and how to report a vulnerability |
| **Contributions** | [CONTRIBUTING.md](CONTRIBUTING.md): where to start, how to set up, and what we look for |
| **Citation** | [CITATION.cff](CITATION.cff), also behind "Cite this repository" on GitHub |

## 📄 Licence

Apache License 2.0. Copyright 2026 brillQ sp. z o.o. The fonts in the reports (Poppins, Caveat, JetBrains Mono) are under the SIL Open Font License 1.1.

Contact: hello@brillq.today

## 🔗 Links

- [brillq.today](https://brillq.today)
