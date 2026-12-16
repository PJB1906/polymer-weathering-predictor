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
