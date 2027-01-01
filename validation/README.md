# Measured on other people's data

The tables, the series and the marks in them come from the people named below. The figures are checked with pandas, NumPy, SciPy and statsmodels. brillQ ran the measurement. `run.py` repeats it.

## What was asked

1. Is every figure in the printed text right, and does the text keep to its token budget?
2. Does Digest name the right rhythm, and none where there is none?
3. Does it tell the unusual stretches and the lasting changes that people marked?

## Whose data and tools

| Source | Used here | Version | Licence |
|---|---|---|---|
| [seaborn-data](https://github.com/mwaskom/seaborn-data) | every CSV file | commit `71e2436` | none stated |
| [vega-datasets](https://github.com/vega/vega-datasets) | every CSV and TSV file | commit `a735a05` | BSD 3-Clause |
| [Rdatasets](https://github.com/vincentarelbundock/Rdatasets) | an eighth of the tables with up to 100,000 cells, drawn by a hash of the name, and the monthly and quarterly series | commit `1dcc2bf` | GPL 3 |
| [M4 competition](https://github.com/Mcompetitions/M4-methods) | 414 hourly series, and a fortieth of the yearly ones, drawn by a hash | commit `6c1067e` | none stated |
| [Numenta Anomaly Benchmark](https://github.com/numenta/NAB) ([Lavin and Ahmad, 2015](https://arxiv.org/abs/1510.03336)) | 58 series with 116 marked windows | commit `ea702d7` | MIT |
| [Turing Change Point Dataset](https://github.com/alan-turing-institute/TCPD) ([van den Burg and Williams, 2020](https://arxiv.org/abs/2003.06222)) | 25 series, each marked by five people, and the results of the authors for 14 algorithms | commit `86aa8eb` | MIT |
| pandas, NumPy, SciPy, statsmodels | every printed figure, computed a second time | 3.1.2, 2.6.0, 1.18.1, 0.15.0 | BSD 3-Clause |
| [rs-bpe](https://pypi.org/project/rs-bpe/) | the tokens of a text in o200k_base, the vocabulary of GPT-4o | 0.1.0 | MIT |

## How it was measured

- **Figures.** Every figure in the printed text is computed again from the file. It must agree in all printed digits.
- **Rhythm.** Hourly series should repeat every day or week, monthly ones every 12 points, quarterly ones every 4. The monthly and quarterly series are those with a clear season (a strength of at least 0.64, the limit of the R package forecast). Yearly series have no calendar rhythm, so any claim is false. The simple rule for comparison takes the highest peak of the autocorrelation.
- **Unusual stretches.** A marked window is found when a listed anomaly lies in it. Digest lists at most six events per series, so the simple rules are held to six as well.
- **Lasting changes** are scored with F1 and covering, as the authors of the dataset define them. A change within 5 points of a mark counts as found.
- **Two halves.** A hash of the name splits files and series. One half served to find mistakes in the library. Rhythm and unusual stretches are shown for the other half. Figures have a right answer, so differences were followed up in all files. The 25 series with lasting changes are not split.
- Digest runs with its default settings. Ranges in brackets are 95% Wilson intervals.

## Results

### Figures and budget

| | Cases | Right |
|---|---:|---:|
| Printed figures about tables | 64,454 | 64,416 = 99.9% (99.9-100.0) |
| Printed figures about series | 3,922 | 3,922 = 100.0% (99.9-100.0) |
| Tables in which every figure agrees | 486 | 483 = 99.4% (98.2-99.8) |
| Series in which every figure agrees | 88 | 88 = 100.0% (95.8-100.0) |
| Tables told within 200, 400 and 800 tokens | 486 | 486 = 100.0% (99.2-100.0) each time |
| Series told within 200 and 400 tokens | 88 | 88 = 100.0% (95.8-100.0) each time |
| The same tables with names of 300 characters or more | 486 | 486, 486 and 485 |
| The same series with names of 300 characters or more | 88 | 88 and 88 |

- All 38 figures that differ come from three files with cells that hold only `-` or `?`. Digest takes them for missing values, pandas for text.
- **Names count as well.** For the last two rows the table and each of its columns got a name of at least 300 characters. One table then needs 819 tokens for a budget of 800.
- **A digest is denser than prose.** It has 2.3 characters per token about tables and 2.0 about series. Counting four characters as a token would spend 1.7 and 2.0 times the budget.

### Rhythm

| | Series | brillQ Digest | Highest autocorrelation peak |
|---|---:|---:|---:|
| Right rhythm, hourly | 225 | **215 = 95.6%** (92.0-97.6) | 209 = 92.9% (88.8-95.6) |
| Right rhythm, monthly | 10 | 10 = 100.0% (72.2-100.0) | 10 = 100.0% (72.2-100.0) |
| Right rhythm, quarterly | 8 | 7 = 87.5% (52.9-97.8) | 7 = 87.5% (52.9-97.8) |
| Rhythm claimed, yearly | 261 | **7 = 2.7%** (1.3-5.4) | 71 = 27.2% (22.2-32.9) |

Digest is given the dates and tries the periods of the calendar. The peak knows no dates. Without them Digest is right in 94.7% (90.9-96.9) of the hourly series.

### Unusual stretches: 61 marked windows in 34 series

| | Windows found | Alarms inside a window | False alarms per series |
|---|---:|---:|---:|
| **brillQ Digest** | 39 = 63.9% (51.4-74.8) | 53 of 147 = 36.1% (28.7-44.1) | 2.8 |
| 3 standard deviations, the six strongest events | 39 = 63.9% (51.4-74.8) | 51 of 143 = 35.7% (28.3-43.8) | 2.7 |
| robust z-score of 3.5, the six strongest events | 40 = 65.6% (53.0-76.3) | 54 of 167 = 32.3% (25.7-39.8) | 3.3 |
| 3 standard deviations, the six strongest points | 32 = 52.5% (40.2-64.5) | 62 of 157 = 39.5% (32.2-47.3) | 2.8 |
| 3 standard deviations, all points | 52 = 85.2% (74.3-92.0) | 626 of 2,505 = 25.0% (23.3-26.7) | 55.3 |
| six random points | 24.9% | 8.7% | |

On these series Digest does as well as a simple rule, and no better.

### Lasting changes: 25 series, each marked by five people

| | F1 | Covering |
|---|---:|---:|
| binseg, the best of the authors' algorithms by F1 | 0.690 | 0.655 |
| **brillQ Digest** | 0.670 | 0.594 |
| amoc, the best by covering | 0.647 | 0.657 |
| no change in any series | 0.647 | 0.557 |

Digest names three changes, and all three lie near a mark. But most people marked a change in 20 of the 25 series. Its score is hardly better than that of a rule that names none.

## What it misses

- **Changes that people see.** Four of five people marked February 1983 in `seatbelts`, the monthly count of British drivers killed or seriously injured. Seat belts had just become compulsory. Digest tells the fall of the last months, but names no change.
- **What is absent.** In one marked window of `ec2_disk_write_bytes_c0d644` every value is zero. A rule that looks for unusual values cannot see that nothing happened.
- **Days of 23 points.** Digest names no rhythm for 10 of the 225 hourly series. In 6 of them the values repeat every 23 points, not 24.

## Limits of the measurement

- **The marks are judgements.** The five people do not agree with each other everywhere. Numenta's own score, which rewards early alarms, is not used.
- **The rule for lasting changes was chosen with a look at one of the 25 series**, `well_log`, and then set on artificial ones. Two other versions of the rule score higher here: 0.702 and 0.630 with nine changes, 0.688 and 0.611 with six. The version in use finds more of the small, lasting changes in artificial series.
- **The first run printed the totals of both halves** before any rule was set. On the half shown here it found 55.7% of the windows, with 40.0% of the alarms inside and 3.1 false alarms per series. The hourly rhythm was right in 95.1%, and a rhythm was claimed in 3.1% of the yearly series. In tables 99.81% of the figures agreed, in series 98.96%, and 54% of the tables kept to 400 tokens.
- **Two things were changed after a look at the results.** The rules with events were added after the first run, because Digest tells neighbouring points as one event. The halves were drawn once more after a partial run, which had put all yearly series into one half.
- Most tables are teaching data, small and clean.

## Repeat it

```bash
pip install -e . -r validation/requirements.txt
python validation/run.py            # measures and writes results.json
python validation/run.py --check    # fails when a figure differs from results.json
```

Python 3.13 and git are needed. It downloads about 16 MB and takes about two minutes. `results.json` holds every figure for both halves.
