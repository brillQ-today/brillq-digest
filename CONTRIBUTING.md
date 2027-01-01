# Contributing to brillQ Digest

Problems, ideas, measurements and pull requests are welcome, in English or Polish.

## Tell us something

- **Something is wrong?** [Open an issue](https://github.com/brillQ-today/brillq-digest/issues/new/choose) with the smallest example that shows it. A few made-up rows with the same peculiarity are enough; say what the digest should have said.
- **A security problem?** Not in an issue, please: [SECURITY.md](SECURITY.md) says how.
- **You measured it on your own data?** There is a form for that. Results that make us look bad are as useful as good ones.
- **A larger change?** Open an issue first, so that we agree on the direction before you spend time on it.

## Good places to start

- **Files that are read wrongly**: numbers and units from other countries (`notation.py`), dates, separators and encodings (`load.py`).
- **A pattern that a person sees in the data and the digest does not mention**, or one that it claims and that is not there (`series.py`, and `changes.py` for lasting changes).
- **A figure that differs from another tool**, with both results.

## Set up

You need Python 3.10 or newer and git.

```bash
git clone https://github.com/brillQ-today/brillq-digest
cd brillq-digest
python -m venv .venv
source .venv/bin/activate                    # on Windows: .venv\Scripts\activate
python -m pip install --upgrade pip          # dependency groups need pip 25.1 or newer
python -m pip install -e . --group dev
```

## Check your change

```bash
python -m pytest                             # about 20 seconds
ruff check .                                 # style
mypy --strict src                            # types
```

```bash
python -m coverage run -m pytest             # lines and branches that no test reaches
python -m coverage combine
python -m coverage report
```

GitHub runs the same checks for every pull request, on Linux with Python 3.10 to 3.15 and on Windows and macOS with Python 3.13, and runs the library [together with the nine others](https://github.com/brillQ-today/brillQ-today/tree/main/integration). The share of lines and branches that the tests run has to stay at 99% or more; the [coverage page](https://github.com/brillQ-today/brillq-digest/tree/coverage) shows every file.

## What we look for

- **A test that fails without your change**, with data that you made up or that may be published.
- **No dependencies.** The library uses the standard library only; `tiktoken` and `tokenizers` are imported when somebody asks for them with `--tokens`. Tools for tests and style belong in the `dev` group of `pyproject.toml`.
- **Messages that a person can act on.** Wrong input gets one line that says what to do and exit code 2, not a traceback.
- **Honest figures.** A number in the README comes from a run that others can repeat, and it says on which data.
- **Plain words** in names, messages and documents.

## Where things are

| | |
|---|---|
| [`changes.py`](src/brillq_digest/changes.py) | Lasting changes of a series: where its level or its trend breaks, and how sure that is |
| [`cli.py`](src/brillq_digest/cli.py) | Command line interface |
| [`load.py`](src/brillq_digest/load.py) | Loading tables from CSV, JSON, lists of rows, column dicts or data frames, and reading dates |
| [`notation.py`](src/brillq_digest/notation.py) | Reading numbers as people write them: decimal marks, groups of thousands, currencies and units |
| [`series.py`](src/brillq_digest/series.py) | Profiling a time series: level, trend, seasonality, lasting changes, anomalies, recent change, shape |
| [`stats.py`](src/brillq_digest/stats.py) | Numeric helpers, standard library only |
| [`table.py`](src/brillq_digest/table.py) | Profiling a table: one summary per column, relationships between columns, example rows |
| [`tokens.py`](src/brillq_digest/tokens.py) | How many tokens a text takes, estimated without a tokenizer or counted with one, and texts that keep to a number of them |
| [`visual.py`](src/brillq_digest/visual.py) | The picture and the report of a digest: the data as it is, with what the digest says about it written on top |
| [`validation/`](validation) | measurements on data made by others |
| [`skills/`](skills) | the skill that teaches coding agents to use the library |
| [`tests/`](tests) | the tests; `test_console.py` and `test_report.py` are the same in every brillQ library |
| `_console.py`, `_stage.py` | terminal output and drawing, the same files in all ten brillQ libraries: please open an issue before you change them |

## Licence of contributions

What you contribute is published under the [Apache License 2.0](LICENSE), like the rest of the project (section 5 of the licence). Please send only work that you may give under it.
