# Measured on other people's data

The tables, the series and the marks in them come from the people named below. The figures are checked with pandas, NumPy, SciPy and statsmodels, and the rules by which a country writes its numbers come from the Unicode CLDR. brillQ ran the measurement. `run.py` repeats it.

## What was asked

1. Is every figure in the printed text right, and does the text keep to its token budget?
2. Are the same numbers read when they are written as in other countries, and does Digest say so when a column can mean two things?
3. Does Digest name the right rhythm, and none where there is none?
4. Does it tell the unusual stretches and the lasting changes that people marked?

## Whose data and tools

| Source | Used here | Version | Licence |
|---|---|---|---|
| [seaborn-data](https://github.com/mwaskom/seaborn-data) | every CSV file | commit `71e2436` | none stated |
| [vega-datasets](https://github.com/vega/vega-datasets) | every CSV and TSV file | commit `a735a05` | BSD 3-Clause |
| [Rdatasets](https://github.com/vincentarelbundock/Rdatasets) | an eighth of the tables with up to 100,000 cells, drawn by a hash of the name, and the monthly and quarterly series | commit `1dcc2bf` | GPL 3 |
| [M4 competition](https://github.com/Mcompetitions/M4-methods) | 414 hourly series, and a fortieth of the yearly ones, drawn by a hash | commit `6c1067e` | none stated |
| [Numenta Anomaly Benchmark](https://github.com/numenta/NAB) ([Lavin and Ahmad, 2015](https://arxiv.org/abs/1510.03336)) | 58 series with 116 marked windows | commit `ea702d7` | MIT |
| [Turing Change Point Dataset](https://github.com/alan-turing-institute/TCPD) ([van den Burg and Williams, 2020](https://arxiv.org/abs/2003.06222)) | 25 series, each marked by five people, and the results of the authors for 13 algorithms and for naming no change at all | commit `86aa8eb` | MIT |
| pandas, NumPy, SciPy, statsmodels | every printed figure, computed a second time | 3.1.2, 2.6.0, 1.18.1, 0.15.0 | BSD 3-Clause |
| [Babel](https://github.com/python-babel/babel) with the [Unicode CLDR](https://cldr.unicode.org/) | how numbers, amounts in euros and percentages are written in 19 places of Europe | 2.19.0 | BSD 3-Clause, Unicode licence |
| [rs-bpe](https://pypi.org/project/rs-bpe/) | the tokens of a text in o200k_base, the vocabulary of GPT-4o and GPT-5 | 0.1.0 | MIT |

## How it was measured

- **Figures.** Every figure in the printed text is computed again from the file. It must agree in all printed digits.
- **Notations.** The columns of the same tables that hold only numbers are written anew by the rules of 19 places, such as `1.234,5` in Germany, `1 234,5` in Poland and `1’234.5` in Switzerland, as plain numbers, as amounts in euros or as percentages. Digest gets the whole table in this form and no hint. A column is right when its minimum, maximum, quartiles, mean and standard deviation are those of the plain numbers.
- **Rhythm.** Hourly series should repeat every day or week, monthly ones every 12 points, quarterly ones every 4. The monthly and quarterly series are those with a clear season (a strength of at least 0.64, the limit of the R package forecast). Yearly series have no calendar rhythm, so any claim is false. The simple rule for comparison takes the highest peak of the autocorrelation.
- **Unusual stretches.** A marked window is found when a listed anomaly lies in it. Digest lists at most six events per series, so the simple rules are held to six as well.
- **Lasting changes** are scored with F1 and covering, as the authors of the dataset define them. A change within 5 points of a mark counts as found. Made-up series, 200 of each kind, tell how often chance alone is taken for a change.
- **Two halves.** A hash of the name splits files and series. One half served to find mistakes in the library and to set its rules. The other was kept aside, and the tables below show it where nothing else is said. Figures have a right answer, so differences were followed up in all files.
- Digest runs with its default settings where nothing else is said. Ranges in brackets are 95% intervals: Wilson's for shares, and for notations and scores the tables or series drawn anew 4,000 times.

## Results

### Figures and budget

| | Cases | Right |
|---|---:|---:|
| Printed figures about tables | 67,072 | 67,034 = 99.9% (99.9-100.0) |
| Printed figures about series | 4,289 | 4,289 = 100.0% (99.9-100.0) |
| Tables in which every figure agrees | 486 | 483 = 99.4% (98.2-99.8) |
| Series in which every figure agrees | 88 | 88 = 100.0% (95.8-100.0) |
| Tables told within 200, 400 and 800 tokens | 486 | 486 = 100.0% (99.2-100.0) each time |
| Series told within 200 and 400 tokens | 88 | 88 = 100.0% (95.8-100.0) each time |
| The same tables with names of 300 characters or more | 486 | 486, 486 and 484 |
| The same series with names of 300 characters or more | 88 | 88 and 88 |

- All 38 figures that differ come from three files with cells that hold only `-` or `?`. Digest takes them for missing values, pandas for text.
- **Names count as well.** For the last two rows the table and each of its columns got a name of at least 300 characters. Two tables then need 802 and 817 tokens for a budget of 800.
- **A digest is denser than prose.** It has 2.3 characters per token about tables and 1.9 about series. Counting four characters as a token would spend 1.7 and 2.1 times the budget.

### Estimated tokens

| The half kept aside | Digests | The estimate is off by, on average | Real tokens for one estimated, 5% to 95% of the digests |
|---|---:|---:|---:|
| Tables | 795 | 2.1% | 0.96 to 1.05 |
| Series | 88 | 1.4% | 0.99 to 1.04 |

- An estimate can be too low, so a digest is laid out with a more careful count. What had to be shortened then fills 84%, 88% and 89% of a budget of 200, 400 and 800 tokens at the median, about tables. Told to count with the tokenizer, Digest fills 96%, 97% and 99%, and never more than all of it.
- **Other tokenizers.** Counted once with the tokenizers of five open models, outside of `run.py`, on 67 digests of the other half: gpt-oss 20B needs 1% fewer tokens than estimated and Granite 4.2 3% more, at the median. Gemma 4, Ministral 3 and Qwen 3.5 read every digit as a token and need 22% to 23% more. For them `digits` is the better way to count: they then need 1% to 2% more than estimated.

### Numbers as 19 places write them

| | The half kept aside | Both halves |
|---|---:|---:|
| Tables | 248 | 444 |
| Columns, each written in 19 ways | 1,174 x 19 = 22,306 | 2,217 x 19 = 42,123 |
| Read as the same numbers, without a word of doubt | **22,114 = 99.1%** (98.2-99.8) | 41,815 = 99.3% (98.7-99.7) |
| Told as unclear | 192 = 0.9% | 308 = 0.7% |
| Read otherwise, without a word | **0** | 0 |
| Right once the user names the decimal mark | 22,306 | 42,123 |

A column is unclear when it holds only numbers such as `1.234` and nothing in the table tells thousands from decimals. 68 of the 308 unclear columns were read right all the same.

### Rhythm

| | Series | brillQ Digest | Highest autocorrelation peak |
|---|---:|---:|---:|
| Right rhythm, hourly | 225 | **215 = 95.6%** (92.0-97.6) | 209 = 92.9% (88.8-95.6) |
| Right rhythm, monthly | 10 | 10 = 100.0% (72.2-100.0) | 10 = 100.0% (72.2-100.0) |
| Right rhythm, quarterly | 8 | 7 = 87.5% (52.9-97.8) | 7 = 87.5% (52.9-97.8) |
| Rhythm claimed, yearly | 261 | **5 = 1.9%** (0.8-4.4) | 71 = 27.2% (22.2-32.9) |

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

| The ten series kept aside | F1 | Covering |
|---|---:|---:|
| **brillQ Digest** | **0.720** (0.62-0.81) | **0.670** (0.60-0.74) |
| bocpd, the best by F1 of the authors' 13 algorithms | 0.664 (0.58-0.75) | 0.606 (0.55-0.67) |
| binseg, the best of them by covering | 0.652 (0.56-0.75) | 0.660 (0.59-0.73) |
| no change in any series | 0.532 (0.43-0.64) | 0.452 (0.36-0.55) |
| brillQ Digest, high sensitivity | 0.743 (0.64-0.84) | 0.607 (0.54-0.68) |
| brillQ Digest, low sensitivity | 0.559 (0.47-0.65) | 0.506 (0.41-0.61) |

| All 25 series | F1 | Covering |
|---|---:|---:|
| **brillQ Digest** | **0.757** (0.69-0.82) | **0.671** (0.61-0.73) |
| binseg, the best by F1 of the authors' 13 algorithms | 0.690 (0.62-0.76) | 0.655 (0.60-0.71) |
| amoc, the best of them by covering | 0.647 (0.57-0.73) | 0.657 (0.59-0.72) |
| no change in any series | 0.647 (0.57-0.72) | 0.557 (0.48-0.63) |

- **No algorithm of the comparison scores higher in either measure**, neither on the ten series nor on all 25. But ten series are few and the intervals overlap, so chance can have a part in the order of the first places.
- Most people marked a change in 20 of the 25 series, and Digest tells one in 15 of them. Most marked none in the 5 others, and there it tells one in 3. 31 of its 41 changes lie within 5 points of a mark.
- **The sensitivity is a choice between two mistakes.** `low` tells 6 changes in the 25 series, 4 of them near a mark, `high` 68, 41 of them near a mark.

| Made-up series in which a change is told (after a jump: near it) | low | normal | high |
|---|---:|---:|---:|
| No change, 300 points, each value independent | 0.0% | 1.5% | 10.5% |
| No change, 300 points that wander (correlation of neighbours 0.9) | 0.5% | 5.5% | 27.5% |
| No change, 50 points that wander as much | 8.0% | 36.5% | 61.5% |
| A jump of one standard deviation in 300 points | 5.5% | 20.5% | 48.0% |
| A jump of two in 300 points | 90.5% | 94.5% | 94.0% |
| A jump of two in 100 points | 14.5% | 34.5% | 53.5% |
| A jump of three in 100 points | 62.0% | 86.0% | 94.0% |

## What it misses

- **Small steps.** A jump as large as the usual spread of the values is told in 20.5% of the made-up series of 300 points.
- **Series that wander.** A price or a level that drifts has stretches that look like lasting changes. In `bank`, a series of daily balances in which none of the five people marked anything, Digest tells one.
- **What is absent.** In one marked window of `ec2_disk_write_bytes_c0d644` every value is zero. A rule that looks for unusual values cannot see that nothing happened.
- **Days of 23 points.** Digest names no rhythm for 10 of the 225 hourly series. In 6 of them the values repeat every 23 points, not 24.

## Limits of the measurement

- **The marks are judgements.** The five people do not agree with each other everywhere. Numenta's own score, which rewards early alarms, is not used.
- **The ten series kept aside were not unknown.** The marks of all 25 had been open from the start, and an earlier rule for lasting changes had been scored on all of them. The rule in use was chosen on the other 15 and on made-up series, and settled before the ten were scored with it.
- **The program that writes numbers in other notations was corrected after a look at the results.** It lost some of the apostrophes in Swiss amounts of a billion and more, and Digest did not take `1272915'272.00` for a number. This had counted as 20 wrong columns in the half kept aside. Digest itself was not changed after that.
- **For the budget the half kept aside is not blind.** A first way to lay out the digests let long names pass the budget in up to 35 of the 486 tables of both halves. The way in use was then chosen on the other half. In running prose of some languages, such as Lithuanian or Croatian, a text can take up to 9% more tokens than the careful count says.
- **The first run printed the totals of both halves** before any rule was set. On the half shown here it found 55.7% of the windows, with 40.0% of the alarms inside and 3.1 false alarms per series. The hourly rhythm was right in 95.1%, and a rhythm was claimed in 3.1% of the yearly series. In tables 99.81% of the figures agreed, in series 98.96%, and 54% of the tables kept to 400 tokens.
- **Two things were changed after a look at the results.** The rules with events were added after the first run, because Digest tells neighbouring points as one event. The halves were drawn once more after a partial run, which had put all yearly series into one half.
- Most tables are teaching data, small and clean.

## Repeat it

```bash
pip install -e . -r validation/requirements.txt
python validation/run.py            # measures and writes results.json
python validation/run.py --check    # fails when a figure differs from results.json
```

Python 3.13 and git are needed. It downloads about 40 MB and takes about five minutes. `results.json` holds every figure for both halves.
