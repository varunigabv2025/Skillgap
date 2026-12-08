# Phase 3: Preprocessing and EDA

## Dataset audit

The four Phase 2 tables are audited for row/column counts, field names and
types, missing cells, duplicate rows and identifiers, score bounds, and
cross-table career/skill references. `career_skills.csv` has 36 rows, not 40:
Machine Learning Engineer/web_development, Data Scientist/web_development,
Backend Developer/deep_learning, and Data Engineer/deep_learning have no
manually specified threshold. Those omissions are undefined values, not
evidence that a skill is irrelevant.

## Controlled messy fixture

`create_messy_data.py` uses a seeded NumPy generator to choose records for
missing/nonnumeric/out-of-range scores, career capitalization/whitespace,
missing/unknown labels, an exact duplicate, and a conflicting duplicate ID.
It copies its input and writes a separate optional fixture plus a JSON manifest.
It never overwrites the generated source CSV. This artificial corruption is
only for testing data-quality handling and must not be used for model training.

## Cleaning rules

`preprocessing.py` normalizes column names and known career labels. Invalid
numeric strings and values outside [0, 100] become missing skill values.
Missing skill features remain present for future imputation fitted only on
training data. Exact duplicate records are removed; all rows for conflicting
IDs, missing IDs, and missing/unknown career targets are quarantined with a
reason. Unknown careers are not mapped to a known career. IQR fences flag
potential outliers but do not remove valid scores. The machine-readable report
records counts and final validation status.

## EDA and transforms

`eda.py` uses Matplotlib's Agg backend and writes ten plots plus JSON summaries
to `reports/eda`. Its distributions and score/career relationships describe
the synthetic generator, not actual student populations. `transformations.py`
provides an unfitted scikit-learn feature pipeline and stable skill column
ordering. The career label is the target; student ID and the synthetic marker
are excluded. Callers must split data before fitting the imputer/scaler.

The CI pipeline generates the source data, validates it, creates the optional
fixture, preprocesses and validates its output, runs EDA and the complete test
suite, then uploads generated CSV/JSON/PNG files as a 14-day Actions artifact.
