---
name: brillq-digest
description: Summarize large tables (CSV or JSON) and time series exactly and compactly with the brillq-digest command before reasoning about them. Use when a data file is too large to read, when asked about trends, outliers, seasonality or distributions in data, or before putting data into a prompt.
license: Apache-2.0
compatibility: Requires Python 3.10+ and the brillq-digest package (pip install git+https://github.com/brillQ-today/brillq-digest).
---

# Reading data through a digest

Do not read thousands of raw rows. Compute a digest and reason from it.

## Steps

1. For a table: `brillq-digest table data.csv --budget 600`. It also reads JSON and JSON Lines, and `-` reads from a pipe.
2. For time series (a time column and numeric columns): `brillq-digest series data.csv --time <time column> --budget 800`
   Add `--value <column>` to focus on specific columns.
   The budget covers the whole text. Exit code 1 means that not even the shortest digest fits: raise `--budget`.
3. Read the digest. Quote its numbers as they are; they are computed from the full data.
4. When a question needs more than the digest (a specific row, a filter, a group total), compute it with code on the file instead of estimating.
5. Use `--json` when a program needs the full profile.

## What to tell the user

- Mention the data size and any missing values or duplicates that affect the answer.
- Name anomalies and level shifts with their timestamps.
- Say that relationships are correlations, not proof of cause.

## Show the result to a person

Save it as a page with a picture on top, one file that works offline, and give the person its path:

```bash
brillq-digest table orders.csv --report orders.html
```

A name ending in `.svg` saves the picture alone.
