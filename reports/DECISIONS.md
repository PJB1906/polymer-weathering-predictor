# Decisions

## Phase 1 — 2026-12-16

- Work through the brief's six phases in order and commit after each.
- Use the 13-field CSV interchange format. Require only source ID, property and value;
  preserve unknown metadata and issue modeling-eligibility warnings.
- Preserve all replicates at validation. No data downloads or measurements are part of the template.
- Use the installed Python 3.14 interpreter (satisfies 3.11+) in a project-local environment.
- Phase 1 uses the standard library; requirements also declare the requested stack for later phases.
- Predictive accuracy has not been evaluated at this stage. Source verification is in progress.

## Phase 2 — 2026-12-16

- Use the original public netSEM 0.7.0 source archive and its declared GPL >=2
  distribution licence. Record the absence of separate dataset-specific licence evidence.
- Retain all three materials. Preserve actual columns and row counts, including the PET
  manual/file discrepancy (37 versus 35 rows; AbsEdge versus FundAbsEdge).
- Leave PET Time and acrylic IrradTot units unknown. Do not infer units from step sizes
  or related articles. Only damp-heat backsheet hours are directly established.
- Map backsheet Hours to dose in h as a documented time proxy; never merge it with
  radiation dose. Do not infer complete formulations or property units.
- Use one-based source row positions as traceability locators, never invented specimens.
- Remove only repeated ingestion of the identical source cell. Retain and log matches
  across different source cells, because specimen identity and independence are unknown.
- Log missing property cells instead of filling them. Flag near matches at rtol=1e-6,
  atol=1e-12 within the same exposure context, without modifying values.
- The rebuild produced 2,400 measurements (1,785 acrylic, 175 PET film, 440 backsheet).
  No measurement was missing, altered or removed; ambiguous matches are retained.

## Phase 3 — 2026-12-16

- Group strictly by source, material, property, exposure type/conditions, dose unit
  and property unit. Retain all descriptive outlier flags without deleting records.
- Minimum modeling feasibility: 12 measured rows, 4 distinct exposure levels, known
  dose unit and exposure type. These thresholds establish feasibility, not accuracy.
- Only the four backsheet properties qualify. PET-film and acrylic data stay in EDA
  but are excluded from models because coordinate units remain unreported.
- The replicate diagnostic uses same-dose readings with at least two rows, weighted
  by row count; specimen identities and independence cannot be established.
- Relative noise scores exclude near-zero medians using max(1e-12, 1% of the cohort
  median absolute value), with absolute deviations retained. This is descriptive
  EDA over all data and is never used to fit, tune or select predictive models.
- A noise share below 0.80 will trigger the app reliability warning. Current shares
  are YI 0.7273, hydrolysis 0.7091, oxidation 0.3273 and crystallization 0.3273.
- Executed the EDA notebook (six code cells, zero execution errors); 9 EDA tests passed.

## Phase 4 — 2026-12-16

- Compare the five requested model families using only dose as input, separately
  for each eligible material/property/exposure/condition/unit/source group.
- Fix all model specifications in advance (`MODELS.md`); do not search or select
  models using held-out performance. The app defaults to the linear baseline.
- Scale inputs/targets only inside each training fit. The power-law exponent has
  fixed numerical bounds [0.1,5]; the curve is not proof of a physical mechanism.
- Reuse the interpolation benchmark model for the app unchanged. Do not refit on
  its held-out rows. The extrapolation protocol has its own independent training
  subset and artifact; the two protocols are not a single untouched test corpus.

## Phase 5 — 2026-12-16

- Hold out complete exposure levels, with ceil(20% of levels) but at least three
  training levels. Interpolation holds 1000 h (12 rows); extrapolation holds 1500 h
  (32 rows). Report each protocol independently, including failures.
- Relative-error eligibility uses max(1e-12, 1% of median absolute training target).
  Exclude near-zero test values only from the relative share and retain absolute
  errors for every test point. No current held-out test values trigger exclusion.
- Generated 40 benchmark rows across four properties and five models; all fits
  succeeded without emitted warnings. The ±10% target was not achieved consistently.
- Hydrolysis reached 100% at the one interpolation holdout but 50% at the highest
  level. This does not establish a validated 100%-accurate property predictor.
- Preserve all 40 training-only benchmark artifacts locally for reproduction;
  regenerate them with the pipeline instead of versioning Python pickle artifacts.
- Models, split separation, training-only scalers, near-zero behavior, failure logging
  and deployment-artifact holdout preservation are covered by 14 model tests.

## Phase 6 — 2026-12-16

- Expose all three materials; show specific exclusion reasons for PET film and PMMA
  instead of manufacturing unsupported dose predictions.
- Use only saved interpolation-trained artifacts. The app never fits, normalizes or
  selects a model using held-out outcomes. Linear remains the declared default.
- Display both benchmark protocols, actual training/held-out points and a separately
  labelled prediction curve. Warn for changed conditions, out-of-range doses,
  near-zero predictions and low/unavailable performance or same-dose evidence.
- Use the fixed 80% reliability warning threshold. All current cohorts are unreliable;
  even hydrolysis's strong single interpolation test does not remove that warning.
- Added an offline pipeline and fresh-clone instructions. Model artifacts remain
  generated local files; no pickle artifacts are needed from external services.
- Twenty pure prediction tests and six real Streamlit AppTests passed. The browser
  rendered the live app and its default prediction/reliability warning.
- A complete pipeline rerun exposed the default 60-second notebook kernel startup
  limit under cold imports. Allow 300 seconds and let nbclient own/clean its kernel;
  do not leave a supplied external kernel manager running after notebook execution.
- Explicitly close SQLite read connections so Windows can replace the rebuilt database.
- Final fresh local clone: the complete offline pipeline exited 0, all six notebook
  code cells executed without error, and database/numerical outputs matched the
  committed run. The full suite passed: 78 tests, no skips, in 97.58 seconds.
- Record the exact verification boundary in `VERIFICATION.md`. Six local phase
  commits are retained; no push or external publication is part of this work.

## GitHub publication — 2026-12-16

- GitHub CLI is signed in as `PJB1906`. No remote or matching repository existed.
- Created [PJB1906/polymer-weathering-predictor](https://github.com/PJB1906/polymer-weathering-predictor)
  as a public repository.
- Keep the existing `master` branch and commit history. Publish the original data,
  provenance, code, executed analysis and actual results; generated local runtime
  artifacts remain excluded by `.gitignore`.
- The publication update changes documentation only. The implementation's verified
  boundary remains the recorded fresh-clone rebuild and 78 passing tests.

## Step 1 of the extension plan: PET film unit — 2026-12-16

- This revises the Phase 2 decision not to infer PET film `Time` units from related articles.
  The unit is now taken from the **originating study**, not inferred from the step size.
  [Gok et al. 2019, PLoS ONE e0212258](https://doi.org/10.1371/journal.pone.0212258) (CC BY 4.0)
  shares authors with the netSEM PET vignette, reports netSEM models over the same variables,
  and states 168-hour steps to 1176 hours. The project brief names this group's published
  PET studies as candidate sources.
- Independent check: the readings per level (7,7,6,5,4,3,2,1) match the study's design of seven
  samples with one withdrawn per step. No measurement value was changed.
- Recorded grade (Tetoron HB3, UV-stabilized) and CyclicQUV conditions (ASTM G154 Cycle 4) from the
  same study. The exposure coordinate stays in hours as a stress proxy; no radiant dose is computed.
- Checked supporting files of Gok et al. 2017 (S1–S7) and 2019 (S1–S4 appendices, S1–S10 figures):
  no row-level measurements. Fitted coefficients are not used to generate data, and no figures are
  digitized. The other grades and exposures in those studies remain unavailable.
- Effect: the five PET film properties become eligible (35 rows, 8 levels each). Splits follow the
  unchanged rule: interpolation holds out 168 and 1008 h (9 readings); extrapolation holds out
  1008 and 1176 h (3 readings). Backsheet metrics are byte-identical to the previous run.
- Observation, not tuning: several PET film properties vary little relative to their magnitude
  (for example ChainScission 1.06–1.27), so the ±10% relative criterion is lenient for them. A naive
  constant baseline will be added in the next validation step so that these scores can be judged.
- The results report is now generated from the actual split assignments instead of fixed text.
  The EDA step deletes plots orphaned by cohort metadata changes.

## Repeated whole-level validation and constant baseline — 2026-12-16

- Added `src/crossval.py`, which runs two fixed schemes on every eligible cohort, with all model
  settings unchanged: leave one interior level out (interpolation), and forward chaining that
  trains on all lower levels and tests the next one (one-step-ahead extrapolation).
  Fold structure is decided by the data's levels alone. Nothing is tuned or selected from the results.
- Added a constant (training-mean) baseline as a reference model, separate from the five compared
  families and not offered in the app. Skill = 1 − MAE(model)/MAE(baseline) on the same readings.
- Kept the original interpolation/extrapolation protocols and deployed app artifacts unchanged,
  so earlier results stay reproducible.
- Findings (from `cv_metrics.csv`; reported, not acted on):
  - The baseline alone reaches 100% within ±10% for PET film ChainScission (both schemes) and
    backsheet hydrolysis (leave one level out). Those ±10% scores therefore carry no dose information.
  - PET film YI: the single-split extrapolation result (power law 100% on 3 readings) did not
    hold under forward chaining (40% over 15 readings across 5 folds).
  - PET film FundAbsEdge and UVStabBleaching show clear skill (up to about +0.8 against the baseline).
- The app's reliability flag still uses the original two protocols. Using cross-validation
  evidence in the app is a possible later change, and would need to be declared before use.

## Monotone models, prediction intervals and baseline-skill reliability rule — 2026-12-16

- Added two monotone model families as declared extensions: first-order kinetics (saturating
  exponential, the standard form for UV-stabilizer depletion) and isotonic regression. Direction
  and parameters come only from each fit's training data. The original five models and the linear
  app default are unchanged.
- Dropped the earlier plan to predict the change from the starting value. Relative error on a
  change is less stable near the start, not more. Handling near-zero values properly needs an
  absolute-tolerance metric, which is left for the metric work.
- Added 90% prediction intervals (`src/intervals.py`), fixed before running. Conformal half-widths
  come from inner cross-validation within each outer fold's training levels, with the same scheme
  as the outer fold. The Gaussian-process posterior interval is checked the same way. Folds with
  fewer than 9 calibration residuals, or fewer than 4 training levels, are skipped and counted.
  Backsheet (4 levels) cannot be conformally calibrated.
- Measured, not acted on: PET film leave-one-level-out conformal coverage is mostly 85–96%.
  The GP posterior is overconfident (about 70–82% when interpolating, and as low as 13% for
  YI under forward chaining).
- **Reliability rule change.** After step 1, the app treated 17 PET film model/property pairs as
  reliable, including all ChainScission models, although a dose-blind constant matches them.
  New fixed rule: a model is unreliable unless its cross-validation skill against the constant
  baseline is > 0 in both schemes, and missing skill also counts as unreliable. The rule can only
  add warnings. Result: 10 of 63 deployed pairs pass every check, all of them PET film
  spectroscopy metrics. The threshold (0) is the natural "better than a constant guess" line and
  was not tuned.

## Time to threshold and prediction intervals in the app — 2026-12-16

- Each deployed (interpolation-trained) model gets a 90% conformal half-width, calibrated by
  leave-one-level-out inside its own training rows (`deployed_intervals.csv`). The interpolation
  held-out level is never used, so the deployed model's benchmark stays valid. With only 3
  training levels, backsheet models get no interval; this is shown, not filled in.
- The app shows the interval only inside the training range, together with the measured
  leave-one-level-out coverage for that model and property.
- Time to threshold: the first dose at which the deployed curve reaches a user limit (absolute,
  or change from the predicted start), interpolated linearly on a 2001-point grid. The band is
  where prediction ± half-width crosses the limit; a missing latest bound is shown as
  "later than the training maximum". Searching beyond the training range is opt-in (up to 2× the
  training maximum), flagged OUT OF RANGE, and given no band.
- The default limit is halfway between the predicted start and end values. It is only a
  convenience for the input field; it is not a material specification.

## Secondary absolute-tolerance metrics — 2026-12-16

- Relative ±10% stays the primary target and the reliability rule is unchanged. Two secondary
  metrics are added, each learned from the fit's training rows only and fixed before results were seen:
  - within 10% of the training value range (max − min): the ±10% idea scaled to how much the
    property actually changes, so it holds up near zero and is not lenient for flat properties;
  - within 2 × pooled within-level replicate SD: as close as a repeat measurement (2σ ≈ 95% of
    single-reading scatter). It is undefined without replicates.
- Findings (reported, not acted on):
  - PET film YI interpolation (leave one level out) is within 10% of range for 93–100% of readings
    with linear, power-law, Gaussian-process, first-order and isotonic models (37–41% for random
    forest and gradient boosting; 30% for the baseline). Extrapolation is 0–27% for every model.
    (Corrected: an earlier version of this entry said 93–100% across all models.)
  - PET film ChainScission is within 10% of range for only about 33% of readings, the same as the
    constant baseline. This confirms that its relative ±10% passes were not informative.
  - Backsheet crystallization, hydrolysis and oxidation: the constant baseline is within replicate
    noise for 100% of readings, so replicate scatter is as large as the dose effect. This matches
    the low same-dose noise floor found in the EDA.

## PMMA acrylic remains excluded — 2026-12-16

- Tried to establish the `IrradTot` unit from the originating 2012 paper. The SPIE full text was
  blocked by a CAPTCHA, which was not bypassed, and the companion MRS paper is paywalled. A later
  open SDLE study (Aung et al., OSTI 2293644) uses MJ/m² for UV photodose but is a different
  experiment with no public data, so it is not used to assign the unit.
- Separate blocker: the 357 rows interleave two exposure ladders with very uneven counts, and YI
  variance grows sharply with dose, which is consistent with unlabelled formulations and light
  sources. Splitting rows by inferred ladder or formulation would be guesswork. PMMA stays in the
  database and EDA, excluded from models.
- What would unlock it: the 2012 paper's methods (unit, formulations, exposure series), or a
  release of the acrylic data with formulation and exposure labels. Obtaining the paper through
  a library would answer the unit question in minutes.
