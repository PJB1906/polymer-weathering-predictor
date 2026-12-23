# Polymer Weathering Property Predictor

A reproducible public-data workflow for weathering measurements, SQLite, exploratory
analysis, seven dose-response models (including two monotone kinetic forms), whole-level
cross-validation against a constant baseline, checked 90% prediction intervals and a
Streamlit screening app.

**The ±10% accuracy target was not achieved consistently.** Inside their training range,
only 10 of 63 deployed model/property combinations pass every reliability check, all of
them PET film spectroscopy metrics (crystallinity, UV absorption edge, UV-stabilizer
bleaching). On relative ±10%, yellowness index fails for every model. Judged instead by
±10% of its training range, PET film yellowness meets the target when interpolating (93–100% of
held-out readings for the curve-based models and the Gaussian process; 37–41% for the tree
models) but not when extrapolating. For several backsheet properties, scatter between
repeat readings is as large as the dose effect. Read the
[actual results, including every benchmark](reports/RESULTS.md) before using a prediction.
A screening estimate is not a replacement for physical testing.
The [verification record](reports/VERIFICATION.md) includes the successful fresh-clone
rebuild; it records 78 tests, and the suite has since grown to 120 passing tests.

A [one-page summary](docs/PROJECT_SUMMARY.md) and [weathering background](docs/WEATHERING_BACKGROUND.md) give the short version and the domain context.

## Install and reproduce from a fresh clone

Use Python 3.11+ with pip. The verified environment is **Python 3.14.7 on Windows**;
exact versions are in [environment.json](reports/environment.json) and
`requirements-lock.txt`. Other Python versions/platforms have not been tested here.

From the cloned project directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m src.pipeline
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m streamlit run app/streamlit_app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

Open the URL printed by Streamlit (normally `http://127.0.0.1:8501`). On macOS/Linux,
use `.venv/bin/python` in place of `.\.venv\Scripts\python`.
For the exact captured environment on Python 3.14, install `requirements-lock.txt`
instead of `requirements.txt`. The lock snapshot's newer packages may require a newer
interpreter than the minimum supported by the flexible requirements.

The pipeline runs locally on CPU with no credentials, API keys, model services or GPU.
It verifies the included raw archive, rebuilds the database, recreates the EDA and
plots, fits the fixed models on grouped splits, exports all metrics/predictions, writes
`reports/RESULTS.md`, and executes `notebooks/01_eda.ipynb`. No measurement is synthesized,
interpolated, filled, averaged or adjusted. Curves shown in the app are model predictions.

All data needed for reproduction are included. If the raw archive is absent, restore
the pinned public download separately, then rebuild:

```powershell
.\.venv\Scripts\python -m src.download
.\.venv\Scripts\python -m src.pipeline
```

Downloads are checksum-verified and an existing raw file is never overwritten.
The recorded source snapshot/download date stays attached to the original data.
The pipeline is offline when the archive and installed dependencies are present.

## Current data and actual coverage

The public `netSEM` 0.7.0 archive supplies **2,400 measurements** across 14
material/property pairs. [SOURCES.md](data/SOURCES.md) records the original URL,
declared GPL >=2 package licence, licence-evidence limitation, SHA-256, download date,
actual file contents and metadata gaps. Original package source and licence text are retained.

| Material | Measurement rows | Prediction status |
|---|---:|---|
| PET film | 175 | Five properties, ASTM G154 Cycle 4 cyclic QUV, 0–1176 h at 8 levels; screening estimates |
| PMMA acrylic | 1,785 | Archived/analysed; irradiation unit and row-level conditions unresolved, no prediction |
| PET backsheet | 440 | Four source-defined properties, damp heat only, 0–1500 h; unreliable screening estimates |

PET film is UV-stabilized Tetoron HB3 under cyclic UV and condensation (ASTM G154 Cycle 4).
The package omits the `Time` unit. Hours come from the originating study,
[Gok et al. 2019](https://doi.org/10.1371/journal.pone.0212258), and are cross-checked against
the file's 7-sample, one-withdrawn-per-step design (see [SOURCES.md](data/SOURCES.md)).
Properties are `YI`, plus UV-Vis (`FundAbsEdge`, `UVStabBleaching`) and FTIR
(`Crystallization`, `ChainScission`) metrics. Haze is not in the public file.

Backsheet data describe a PET/PET/EVA laminate at **85 deg C, 85% RH, no irradiance**.
The modeled exposure coordinate is hours as a damp-heat stress proxy, not radiation dose.
Properties are yellowness index (`YI`), `oxidation`, `hydrolysis`, and `crystallization`
from source-defined FTIR metrics. These data do not measure tensile strength or haze.
Unknown response units stay empty; crystallization is explicitly a peak ratio.

No readings were removed. The duplicate log records 17,678 candidate matching-reading
**pairs**, retained because different source cells may be genuine replicates. Physical
specimen IDs are unavailable, so sample independence is unverified.

## Validation and app behavior

Five fixed model families are compared per eligible cohort: linear regression,
SciPy power law, random forest, gradient boosting and Gaussian process. Two monotone
extensions are added: **first-order kinetics** (y = y∞ + (y₀ − y∞)·e^(−k·dose), the usual
form for consumption of a UV stabilizer) and **isotonic regression**. Their direction of
change comes from training data only (see [MODELS.md](reports/MODELS.md)). No test-based
tuning or model ranking occurs; the app defaults to the predeclared linear baseline.

`src/intervals.py` builds **90% prediction intervals**. Conformal intervals are calibrated
inside each fold's training levels, and the Gaussian process's own interval is also
checked. Coverage is measured on held-out levels. When interpolating, conformal coverage
is close to 90% for PET film. The Gaussian process's own interval is overconfident,
especially when extrapolating.

Whole exposure levels are held out. For the backsheet, interpolation tests 1000 h
(12 readings) after training on 0/500/1500 h, and extrapolation tests 1500 h (32 readings)
after training on 0/500/1000 h. For PET film, interpolation tests 168 and 1008 h (9 readings),
and extrapolation tests 1008 and 1176 h (only 3 readings). Fitting and all learned
scaling use only the corresponding training subset. The two protocols use different
fits; their holdouts are not a single untouched test set.

Because each of those protocols rests on one or two held-out levels, `src/crossval.py`
also repeats the test across every usable level. **Leave one level out** holds out each
interior level once, and **forward chaining** predicts each level from all lower levels.
Both are compared with a **constant baseline** (the training mean, which ignores dose).
Skill = 1 − MAE(model)/MAE(baseline) shows whether a ±10% hit reflects learned dose
dependence. For PET film chain scission and backsheet hydrolysis, the baseline alone
reaches 100% within ±10%, so those scores are not evidence of predictive skill.
See the cross-validation section of [RESULTS.md](reports/RESULTS.md).

The app loads the saved interpolation-trained estimator unchanged, preserving that
model's test holdout. It displays both protocols, sample counts, MAE, RMSE, relative
denominators and the measured-data plot. Near-zero test values are excluded only from
the relative share using a training-derived threshold; absolute errors include them.

`OUT OF RANGE` means the requested dose is outside the deployed training range or the
user reports different conditions. `UNRELIABLE` means either held-out protocol or
the same-dose within-10% share is unavailable or below the declared **80%** warning
threshold, or when the model fails to beat the constant baseline (skill > 0) in either
cross-validation scheme. The 80% threshold does not redefine the ±10% target. Same-dose spread is a
replicate proxy because specimen identities are unknown. All four backsheet properties
fall below that threshold. PET film same-dose shares are 94–100%, so its warnings depend on
the held-out scores of the selected model. A near-zero prediction also shows the absolute-error warning.

**Prediction interval and time to threshold.** Inside the training range, the app shows a
90% conformal interval around the prediction, with its measured leave-one-level-out
coverage. It also answers "how many hours until this property rises above (or falls below)
a limit?" The limit can be an absolute value or a change from the predicted start. The
answer is the first exposure at which the model curve reaches the limit, with an
earliest/latest band from where the interval edges cross it. Searching beyond the training
range needs an explicit opt-in, is flagged `OUT OF RANGE`, and has no band. Backsheet models
have no interval, because three training levels cannot be calibrated, and the app says so.
These are screening estimates under the published test conditions, not service-life predictions.

## Individual commands and files

```powershell
# Header-only template check; a normal empty measurement file is rejected
.\.venv\Scripts\python -m src.validate data/templates/weathering_measurements.csv --allow-empty

# Rebuild only the database, standard CSV and cleaning logs from data/raw/
.\.venv\Scripts\python -m src.ingest

# Individual subsequent stages
.\.venv\Scripts\python -m src.eda
.\.venv\Scripts\python -m src.evaluate
.\.venv\Scripts\python -m src.crossval
.\.venv\Scripts\python -m src.reporting
.\.venv\Scripts\python scripts/make_notebook.py --execute
```

| Location | Contents |
|---|---|
| [Template documentation](docs/DATA_TEMPLATE.md) | 13-field contract and validator rules |
| `data/raw/` | Immutable original package archive |
| `data/processed/` | Long-form CSV and rebuilt `weathering.db` |
| `notebooks/01_eda.ipynb` | Executed EDA, missingness, spread, plots and eligibility conclusion |
| `reports/cleaning_counts.csv`, `duplicate_log.csv`, `missing_measurements.csv` | Cleaning audit |
| `reports/eda_summary.csv`, `eligibility.csv`, `replicate_groups.csv`, `outliers.csv` | Descriptive evidence and eligibility |
| `reports/metrics.csv`, `test_predictions.csv`, `split_assignments.csv` | Every benchmark, test prediction and split role |
| `reports/cv_metrics.csv`, `cv_folds.csv`, `cv_predictions.csv` | Whole-level cross-validation, baseline and skill |
| `reports/models/` | Locally generated estimators and catalog; ignored by Git and rebuilt by pipeline |
| [Model specifications](reports/MODELS.md) | Hyperparameters fixed before tests |
| [Decisions](reports/DECISIONS.md) | Assumptions and phase decisions |

Run the pipeline before the full test suite so real-artifact app tests execute;
five of these app tests skip if model artifacts have not yet been generated. Tests
cover malformed rows, duplicate policy, unknown metadata, source mappings, same-dose
diagnostics, dose separation, training-only scaling, near-zero metrics, failure logging
and app interactions. Invented fixtures exist only in `tests/`.

## Limitations and remaining data needs

Public data only; few materials; **no complete formulation or additive information**.
For PET film, only the grade and a single-sample NMR identification of its UV absorber
are known; the full commercial formulation is not. Missing specimen IDs prevent
specimen-independent tests. One or two held-out levels per protocol are weak validation,
especially PET film extrapolation with 3 readings. Several PET film metrics change little
relative to their magnitude, so ±10% relative accuracy is lenient for them. Performance does
not transfer to outdoor conditions, other temperatures/humidities, grades, additives or
unmeasured properties. The originating PET studies also measured other grades, exposures
and haze, but published no row-level data, so those are not included.

PMMA prediction remains unavailable. Its irradiation unit is unreported, and its rows mix
two interleaved exposure ladders, probably several unlabelled formulations as well. The
originating 2012 paper could not be accessed (paywall or CAPTCHA). See [SOURCES.md](data/SOURCES.md). More licensed datasets with confirmed units, specimen identifiers and
exposure levels are needed to test and improve the ±10% target. No missing measurements
or metadata are guessed to make the demonstration appear complete.
