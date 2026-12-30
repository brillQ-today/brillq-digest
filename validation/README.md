# Does the text say what is in the data?

brillQ Digest describes tables and time series in a few hundred tokens. Here its text is compared with the data, with marks made by people and with simple rules. The data and the marks come from others. brillQ ran the measurement, and `run.py` repeats it.

## Whose data

| Data | Used here | Licence |
|---|---|---|
| [seaborn-data](https://github.com/mwaskom/seaborn-data), [vega-datasets](https://github.com/vega/vega-datasets), [Rdatasets](https://github.com/vincentarelbundock/Rdatasets) | 486 tables: all CSV and TSV files of the first two, and an eighth of the third, drawn by a hash of the name, up to 100,000 cells | none stated, BSD-3, GPL-3 |
| [Turing Change Point Dataset](https://github.com/alan-turing-institute/TCPD), van den Burg and Williams, 2020, [arXiv 2003.06222](https://arxiv.org/abs/2003.06222) | 25 series, each marked by five people | MIT |
| [Numenta Anomaly Benchmark](https://github.com/numenta/NAB), Lavin and Ahmad, 2015, [arXiv 1510.03336](https://arxiv.org/abs/1510.03336) | 58 series with 116 labelled windows | MIT |
| [M4 competition](https://github.com/Mcompetitions/M4-methods) and R series from Rdatasets | 414 hourly, 499 yearly, 23 monthly and 13 quarterly series | none stated, GPL-3 |

## How it was measured

- **Figures.** Every figure in the printed text is computed again from the file with pandas, NumPy, SciPy and statsmodels. It must agree in all printed digits.
- **Tokens** are counted with o200k_base, the vocabulary of GPT-4o.
- **Level shifts** are scored with F1 and covering, as the authors of the dataset define them. A shift within 5 points of a mark counts as found.
- **Anomalies.** A labelled window is found when a listed anomaly lies in it. Digest lists at most six events per series. The simple rules are held to six as well.
- **Rhythm.** Hourly series should repeat every day or week, monthly ones every 12 points, quarterly ones every 4. The monthly and quarterly series are those with a clear season (strength of at least 0.64, the limit of the R package forecast). Yearly series have no calendar rhythm, so any claim is false. They are a fortieth of those in M4, drawn by a hash.
- Digest runs with its default settings. Files and series are split into halves by a hash of the name. Rhythm and anomalies are shown for the half on which no rule was set.

## Results

Shares with 95% confidence intervals (Wilson).

| Question | brillQ Digest | For comparison | Cases |
|---|---|---|---|
| Tables in which every figure agrees | **99.4%** [98, 100] | | 486 tables, 50,323 figures |
| Series in which every figure agrees | **100%** [96, 100] | | 88 series, 3,922 figures |
| Tables told within 200, 400 and 800 tokens | **100%** [99, 100] each | counting four characters as a token would spend 1.6 times the budget | 486 |
| Series told within 200 and 400 tokens | **100%** [96, 100] each | the same: 2.0 times | 88 |
| Right rhythm, hourly | **95.6%** [92, 98] | 92.9% [89, 96], highest autocorrelation peak | 225 |
| Right rhythm, monthly | **100%** [72, 100] | 100% [72, 100], the same | 10 |
| Right rhythm, quarterly | **87.5%** [53, 98] | 87.5% [53, 98], the same | 8 |
| False rhythm, yearly | **2.7%** [1, 5] | 27.2% [22, 33], the same | 261 |

| Anomalies: 61 windows in 34 series | Windows found | Alarms inside a window | False alarms per series |
|---|---|---|---|
| **brillQ Digest** | **63.9%** [51, 75] | **36.1%** [29, 44] | **2.8** |
| 3 standard deviations, six strongest events | 63.9% [51, 75] | 35.7% [28, 44] | 2.7 |
| robust z-score of 3.5, six strongest events | 65.6% [53, 76] | 32.3% [26, 40] | 3.3 |
| 3 standard deviations, six strongest points | 52.5% [40, 64] | 39.5% [32, 47] | 2.8 |
| 3 standard deviations, all points | 85.2% [74, 92] | 25.0% [23, 27] | 55.3 |
| six random points | 24.9% | 8.7% | |

| Level shifts: 25 series | F1 | Covering |
|---|---|---|
| binseg, the best of the authors' 13 algorithms by F1 | 0.690 | 0.655 |
| **brillQ Digest** | **0.670** | **0.594** |
| amoc, the best by covering | 0.647 | 0.657 |
| no shift in any series | 0.647 | 0.557 |

- Digest is given the dates and tries the natural periods of the calendar. The autocorrelation peak knows no dates. Without them Digest is right in 94.7% [91, 97] of the hourly series.
- On these series Digest finds anomalies as well as a simple rule, and no better.
- Its level shifts are hardly better than naming none. It names 3 in the 25 series. All three lie near a mark, but in 20 series most people marked a change.

## What it misses

- **Shifts that people see.** Four of five people marked February 1983 in `seatbelts`, the monthly count of British drivers killed or seriously injured. Seat belts had just become compulsory. Digest tells the fall of the last months, but names no shift.
- **What is absent.** In one labelled window of `ec2_disk_write_bytes_c0d644` every value is zero. A rule that looks for unusual values cannot see that nothing happened.
- **Days of 23 points.** Digest names no rhythm for 10 of the 225 hourly series. In 6 of them the values repeat every 23 points, not 24.
- **Other readings of a cell.** All 38 differing figures come from three files with cells that hold only `-` or `?`. Digest takes them for missing values, pandas for text.

## Limits

- **The Turing series are not split.** A look at one of them, `well_log`, led to artificial series, on which the width of the compared windows was set. Two other versions of the rule score higher here: 0.702 and 0.630 with nine shifts, 0.688 and 0.611 with six. The version in use finds more of the small, lasting shifts in artificial series.
- The first run printed the totals of both halves before any rule was set. On the half shown here it gave 55.7% of the windows, 40.0% of the alarms inside and 3.1 false alarms. The hourly rhythm was right in 95.1%, and 3.1% of the yearly claims were false. The rows with events were added after that run, because Digest tells neighbouring points as one event. The split was drawn once more after a partial run, which had put all yearly series into one half.
- Figures have a right answer, so differences were followed up in all files. In the first run 99.81% of the figures in tables and 98.96% of those in series agreed.
- The estimate of tokens was set on one half, and the budget holds in both. In the first run 54% of the tables kept to 400 tokens.
- The labels are judgements. NAB's own score, which rewards early alarms, is not used.
- Most tables are teaching data, small and clean.

## Repeat it

```bash
pip install -e . -r validation/requirements.txt
python validation/run.py            # about 2 minutes, downloads about 16 MB with git
python validation/run.py --check    # exits 1 when a figure differs from results.json
```

`results.json` holds every figure for both halves, with the commit of each source.
