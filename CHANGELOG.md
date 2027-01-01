# Changelog

## 0.1.0

First public release.

- Table profiles: column types, missing values, distributions with mean and standard deviation, outliers, categories, dates, yes or no values, identifiers, text, duplicates, correlations, group effects and example rows.
- Time series profiles: level, Theil-Sen trend, seasonality by autocorrelation, level shifts, anomalies apart from trend and season, gaps, recent change and key points of the shape.
- English and Polish number notation, common date formats, CSV with any delimiter, JSON and JSON Lines, rows, column dicts and data frames of pandas, Polars and Arrow.
- Every value keeps a column of its own, also when nested fields, fields with dots in their names and repeated names would get the same one. Fields next to the rows of a JSON answer and comments above the header of a CSV file are told.
- Text digests within a token budget, counted about as tokenizers do. The budget covers the whole text with every name in it, overlong names are shortened, and a warning tells when not even the shortest digest fits. JSON profiles.
- Every printed figure checked with pandas, SciPy and statsmodels on public tables and series, and findings compared with the marks of people (`validation/`).
- `brillq-digest table` and `brillq-digest series` commands.
- Agent Skill in `skills/brillq-digest`.
- `brillq-digest demo`: a tour on built-in sample data that needs no setup, and an overview when the command is run without arguments.
- Coloured output on terminals (switched off by `NO_COLOR`), one-line messages instead of tracebacks for wrong input, and `python -m brillq_digest` as a second way to start the tool.
- Visual reports: `brillq-digest table orders.csv --report orders.html` saves the result as an animated picture (`.svg`) or a self-contained page (`.html`), in light and dark.
