# Polymer Weathering Property Predictor: one-page summary

**Question.** Given a polymer, a property and an exposure, how will the property change, and when
should that prediction *not* be trusted?

**Data (public only).** The CRAN `netSEM` 0.7.0 archive from Case Western Reserve's SDLE Research
Center provides 2,400 measurements: PET film under ASTM G154 Cycle 4 cyclic UV/condensation, a
PET/PET/EVA backsheet under 85 °C / 85% RH damp heat, and PMMA. Every unit, grade and condition is
traced to a source. The PET film's undocumented time unit was established from the originating
study ([Gok et al. 2019](https://doi.org/10.1371/journal.pone.0212258)) and cross-checked against
the file's sampling design. PMMA stays excluded: its dose unit is unpublished, and its rows mix
unlabelled formulations.

**Method.**
- One command rebuilds a validated SQLite database and every result from the raw archive.
- Seven dose–response models: linear, power law, random forest, gradient boosting, Gaussian
  process, and two monotone forms (first-order kinetics and isotonic regression).
- No model is selected using test data.
- Validation never splits an exposure level between training and testing:
  - **leave one level out** tests interpolation;
  - **forward chaining** tests one-step-ahead extrapolation;
  - every model is compared with a **dose-blind constant baseline**.
- 90% **conformal prediction intervals** are calibrated inside each training set, and their
  coverage is measured on held-out levels.
- A Streamlit app gives the prediction, its interval, and **time to threshold** ("hours until this
  property crosses a limit") with a 90% band. It flags out-of-range and unreliable cases.

## Key results

| Finding | Evidence (PET film unless noted) |
|---|---|
| Stabilizer depletion follows first-order kinetics | UV-stabilizer bleaching: within ±10% for 100% of held-out readings (leave one level out) and 93% (forward chaining), against 7% and 0% for the constant baseline. Skill against the baseline: +0.81 / +0.85. |
| Yellowing is predictable between tested exposures, not beyond them | Within ±10% of its range: 93–100% when interpolating (curve models and Gaussian process), but 0–27% when extrapolating, for every model. |
| Some ±10% "successes" were meaningless | Chain scission: the constant baseline is also 100% within ±10%, and models do not beat it (skill ≤ 0). The app now flags any model that does not beat the baseline as unreliable. |
| Intervals are honest when interpolating; GP's own intervals are not | Conformal 90% intervals cover a median of 89% of held-out readings (74–100%). The Gaussian process's own interval covers 70% for YI when interpolating and 13% when extrapolating. |
| Backsheet data are limited by measurement scatter | Repeat readings scatter as much as the whole dose effect (the constant baseline is within replicate noise for 100% of readings for three properties). Only 4 exposure levels, so no intervals can be calibrated. |
| Overall | **The ±10% target was not met consistently.** 10 of 63 deployed model/property pairs pass every reliability check, all of them PET film spectroscopy metrics. |

## Limitations

- Public data only: two PET products under one exposure each, with no formulation variation
  beyond a single UV-stabilized grade.
- 4–8 exposure levels per cohort and no specimen IDs.
- Lab hours are not converted to service life.

## With industrial data, next steps would be

- Formulation descriptors (stabilizer type and loading) as model inputs.
- Spectrally defined dose at several irradiance and temperature levels, to fit reciprocity and
  Arrhenius terms.
- Specimen-level mixed-effects models.
- Outdoor-referenced acceleration factors with uncertainty.
- Active learning to choose the exposure steps that most reduce prediction uncertainty.

*Reproduce:* see [README](../README.md). *Background:* [WEATHERING_BACKGROUND.md](WEATHERING_BACKGROUND.md).
*Full results:* [RESULTS.md](../reports/RESULTS.md). *Decisions:* [DECISIONS.md](../reports/DECISIONS.md).
