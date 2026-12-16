"""Generate the results narrative from saved evidence, without hand-edited scores."""
from __future__ import annotations

import importlib.metadata
import json
import platform
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def table(frame: pd.DataFrame) -> str:
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")
    return "\n".join([
        "| " + " | ".join(map(cell, frame.columns)) + " |",
        "| " + " | ".join("---" for _ in frame.columns) + " |",
        *["| " + " | ".join(map(cell, row)) + " |" for row in frame.itertuples(index=False, name=None)],
    ])


def fmt(value, *, percent=False):
    if pd.isna(value):
        return "unavailable"
    return f"{100 * value:.1f}%" if percent else f"{value:.6g}"


def _levels(values) -> str:
    return ", ".join(f"{v:g}" for v in sorted(set(values)))


def split_summary(assignments: pd.DataFrame) -> pd.DataFrame:
    """Describe actual held-out dose levels per cohort, deduplicating identical property splits."""
    rows = []
    keys = ["material", "exposure_type", "dose_unit", "protocol"]
    for key, group in assignments.groupby(keys + ["property"], sort=True):
        train, test = group[group["role"] == "train"], group[group["role"] == "test"]
        rows.append({
            "Material": key[0], "Exposure": key[1], "Protocol": key[3],
            "Training levels": f"{_levels(train['dose'])} {key[2]}",
            "Held-out levels": f"{_levels(test['dose'])} {key[2]}",
            "Train readings": len(train), "Test readings": len(test),
        })
    frame = pd.DataFrame(rows)
    return frame.drop_duplicates().reset_index(drop=True)


SCHEME_LABELS = {"leave_one_level_out": "Leave one level out", "forward_chaining": "Forward chaining"}


def crossval_sections(directory: Path) -> list[str]:
    """Report repeated whole-level cross-validation, judged against the constant baseline."""
    path = directory / "cv_metrics.csv"
    if not path.is_file():
        return ["## Cross-validation across all exposure levels",
                "Not available: run `python -m src.crossval` (included in the pipeline)."]
    cv = pd.read_csv(path)
    folds = pd.read_csv(directory / "cv_folds.csv", keep_default_na=False)
    sections = [
        "## Cross-validation across all exposure levels",
        "The two protocols above each rest on one or two held-out levels. This section repeats "
        "the test across every usable level, with all hyperparameters unchanged:",
        "- **Leave one level out** holds out each interior level once and trains on all others "
        "(interpolation).\n- **Forward chaining** trains on every level below a test level and "
        "predicts that level (one-step-ahead extrapolation), starting from three training levels.",
        "A **constant baseline** predicts the training mean and ignores dose. **Skill** is "
        "`1 - MAE(model) / MAE(baseline)` on the same readings: above 0 means the model beats "
        "the baseline, 0 means no better, below 0 means worse. Results are pooled over folds. "
        "No scheme or skill value selects a model, and the app default stays linear. "
        "Every fold and prediction is in `cv_folds.csv` and `cv_predictions.csv`.",
    ]
    baseline = cv[cv["model"] == "constant_baseline"]
    trivial = baseline[baseline["share_within_10pct"] >= 0.8]
    sections.append(
        "**Baseline check.** Where the dose-blind baseline already reaches ≥80% within ±10%, a "
        "±10% score says nothing about dose dependence; judge those cohorts by skill and MAE instead. "
        "Affected: " + (", ".join(
            f"{r.material} {r.property} ({SCHEME_LABELS[r.scheme].lower()}, {fmt(r.share_within_10pct, percent=True)})"
            for r in trivial.itertuples()) or "none") + "."
    )
    noisy = baseline[baseline["share_within_noise_tol"] >= 0.8]
    sections.append(
        "**Noise check.** Where the dose-blind baseline is already within replicate noise for ≥80% of "
        "readings, the scatter between repeat readings is as large as the change being predicted. "
        "No model can show its value there without more precise or more independent measurements. "
        "Affected: " + (", ".join(
            f"{r.material} {r.property} ({SCHEME_LABELS[r.scheme].lower()}, {fmt(r.share_within_noise_tol, percent=True)})"
            for r in noisy.itertuples()) or "none") + "."
    )
    for scheme in ("leave_one_level_out", "forward_chaining"):
        subset = cv[cv["scheme"] == scheme].copy()
        view = pd.DataFrame({
            "Material": subset["material"], "Property": subset["property"], "Model": subset["model"],
            "Folds": subset["n_folds"].astype(str) + (subset["n_failed_folds"].gt(0).map(
                {True: " (", False: ""}) + subset["n_failed_folds"].where(
                subset["n_failed_folds"].gt(0), "").astype(str) + subset["n_failed_folds"].gt(0).map(
                {True: " failed)", False: ""})),
            "Test levels": subset["test_levels"],
            "n test": subset["n_test"],
            "Within ±10%": subset["share_within_10pct"].map(lambda x: fmt(x, percent=True)),
            "Within ±10% of range": subset["share_within_range_tol"].map(lambda x: fmt(x, percent=True)),
            "Within replicate noise": subset["share_within_noise_tol"].map(lambda x: fmt(x, percent=True)),
            "MAE": subset["mae"].map(fmt), "RMSE": subset["rmse"].map(fmt),
            "Skill vs baseline": subset["mae_skill_vs_baseline"].map(lambda x: "n/a" if pd.isna(x) else f"{x:+.2f}"),
        })
        sections.extend([f"### {SCHEME_LABELS[scheme]}", table(view)])
    warned = folds[folds["fit_warnings"].astype(str).str.len() > 0]
    failed = folds[folds["status"] != "ok"]
    sections.append(
        f"{len(folds)} cross-validation fits; {len(failed)} failed; {len(warned)} emitted fit warnings "
        "(listed in `cv_folds.csv`). Backsheet leave-one-level-out has only two folds and forward "
        "chaining one, so this mainly strengthens the PET film evidence."
    )
    return sections


def _coverage_summary(frame: pd.DataFrame) -> str:
    values = frame["coverage"].dropna()
    if values.empty:
        return "not evaluable"
    return (f"median {fmt(values.median(), percent=True)} (range {fmt(values.min(), percent=True)}–"
            f"{fmt(values.max(), percent=True)}) over {len(values)} model/property rows, "
            f"{int(frame['n_test'].sum())} readings")


def interval_sections(directory: Path) -> list[str]:
    """Report measured coverage of 90% intervals; nothing here is tuned to the outcome."""
    path = directory / "interval_metrics.csv"
    if not path.is_file():
        return ["## Prediction intervals", "Not available: run `python -m src.intervals`."]
    iv = pd.read_csv(path)
    done = iv[iv["n_test"] > 0]
    skipped = iv[iv["n_test"] == 0]
    sections = [
        "## Prediction intervals (nominal 90%)",
        "**Conformal:** for each cross-validation fold, the model is cross-validated again inside "
        "that fold's training levels with the same scheme. The 90% half-width is the conformal "
        "quantile of those inner errors (it needs at least 9). The held-out level only measures "
        "**coverage**: the share of its readings inside the interval. **GP posterior:** the Gaussian "
        "process's own interval, prediction ± 1.645 standard deviations. Readings at one level are "
        "correlated, so coverage is measured, not guaranteed. Folds too small to calibrate are "
        "skipped and counted, never filled in. Details are in `interval_metrics.csv` and "
        "`interval_predictions.csv`.",
        "**Interval within ±10%** is the share of predictions whose 90% interval fits inside ±10% "
        "of the prediction. That is when the model itself can claim the target with 90% confidence.",
    ]
    for scheme in ("leave_one_level_out", "forward_chaining"):
        for method, label in (("conformal", "Conformal"), ("gp_posterior", "GP posterior")):
            subset = done[(done["scheme"] == scheme) & (done["method"] == method)]
            sections.append(f"- {SCHEME_LABELS[scheme]}, {label}: coverage {_coverage_summary(subset)}.")
    if len(skipped):
        lines = skipped.groupby(["material", "scheme", "method"]).size().reset_index()
        sections.append("Not evaluable (too few levels for calibration): " + "; ".join(
            f"{r.material} {SCHEME_LABELS[r.scheme].lower()} {r.method}" for r in lines.itertuples()) + ".")
    deployed_path = directory / "deployed_intervals.csv"
    if deployed_path.is_file():
        deployed = pd.read_csv(deployed_path, keep_default_na=False)
        by_material = deployed.groupby("material")["status"].apply(lambda s: f"{int((s == 'ok').sum())}/{len(s)}")
        sections.append(
            "**Intervals in the app.** Each deployed model gets a 90% conformal half-width, calibrated by "
            "leave-one-level-out inside its own training rows, so its held-out level stays unused. The app "
            "uses it for the prediction interval and the time-to-threshold band, inside the training range only. "
            "Available: " + "; ".join(f"{m} {v}" for m, v in by_material.items())
            + ". Unavailable cases are listed with their reason in `deployed_intervals.csv`.")
    for scheme in ("leave_one_level_out", "forward_chaining"):
        subset = done[done["scheme"] == scheme]
        view = pd.DataFrame({
            "Material": subset["material"], "Property": subset["property"], "Model": subset["model"],
            "Method": subset["method"],
            "Folds used / skipped": subset["n_folds_evaluated"].astype(str) + " / " + subset["n_folds_skipped"].astype(str),
            "n test": subset["n_test"],
            "Coverage": subset["coverage"].map(lambda x: fmt(x, percent=True)),
            "Median half-width / actual": subset["median_relative_halfwidth"].map(lambda x: fmt(x, percent=True)),
            "Interval within ±10%": subset["share_interval_within_10pct"].map(lambda x: fmt(x, percent=True)),
        })
        sections.extend([f"### Intervals: {SCHEME_LABELS[scheme].lower()}", table(view)])
    return sections


def reliable_summary(directory: Path) -> str:
    """Count deployed models passing every app reliability check, using the app's own rule."""
    from src.predict import assess_prediction, load_catalog, load_cv_skill

    catalog_path = directory / "models/catalog.json"
    if not catalog_path.is_file():
        return ""
    catalog = load_catalog(catalog_path)
    eligibility = pd.read_csv(directory / "eligibility.csv", keep_default_na=False)
    skills = load_cv_skill(directory / "cv_metrics.csv")
    passing, total = [], 0
    for entry in catalog["models"]:
        if entry["status"] != "ok":
            continue
        total += 1
        group = entry["group"]
        noise = eligibility[(eligibility["material"] == group["material"])
                            & (eligibility["property"] == group["property"])
                            & (eligibility["source_id"] == group["source_id"])]["noise_floor"]
        noise = float(noise.iloc[0]) if len(noise) and noise.iloc[0] != "" else None
        midpoint = (float(entry["training_min"]) + float(entry["training_max"])) / 2
        result = assess_prediction(entry, midpoint, noise,
                                   cv_skill=skills.get((entry["group_id"], entry["model"]), {}))
        if not result["unreliable"]:
            passing.append(f"{group['material']} {group['property']} ({entry['model']})")
    return (f"Inside their training range, {len(passing)} of {total} deployed model/property "
            "combinations pass every reliability check: " + (", ".join(passing) or "none") + ".")


def write_results(directory: Path = ROOT / "reports"):
    directory = Path(directory)
    metrics = pd.read_csv(directory / "metrics.csv", keep_default_na=False)
    eligibility = pd.read_csv(directory / "eligibility.csv", keep_default_na=False)
    counts = pd.read_csv(directory / "cleaning_counts.csv")
    duplicates = pd.read_csv(directory / "duplicate_log.csv")
    missing = pd.read_csv(directory / "missing_measurements.csv")
    assignments = pd.read_csv(directory / "split_assignments.csv", keep_default_na=False)
    splits = split_summary(assignments)
    deployed = splits[splits["Protocol"] == "interpolation"]
    for column in ("share_within_10pct", "mae", "rmse"):
        metrics[column] = pd.to_numeric(metrics[column], errors="coerce")
    accepted = eligibility[eligibility["eligible"].astype(str).str.lower() == "true"]
    excluded = eligibility[eligibility["eligible"].astype(str).str.lower() != "true"]
    env = {
        "python": sys.version.split()[0], "platform": platform.platform(),
        "packages": {name: importlib.metadata.version(name) for name in (
            "numpy", "pandas", "scipy", "scikit-learn", "matplotlib", "streamlit",
            "rdata", "pytest", "nbformat", "nbclient", "ipykernel",
        )},
    }
    (directory / "environment.json").write_text(json.dumps(env, indent=2), encoding="utf-8")
    accepted_table = accepted[["material", "property", "rows", "dose_levels", "noise_floor"]].copy()
    accepted_table["noise_floor"] = pd.to_numeric(accepted_table["noise_floor"]).map(lambda x: fmt(x, percent=True))
    sections = [
        "# Actual held-out results",
        "Generated by `python -m src.reporting` from machine-readable reports. No scores are hand-entered.",
        "## Outcome",
        "**The ±10% accuracy target was not achieved consistently.** These data support a limited "
        "screening demonstration, not a validated general-purpose property predictor. The app keeps "
        "the predeclared linear baseline as its default; no test results select a winning model.",
        "## Data and eligibility",
        f"The unchanged public netSEM 0.7.0 archive supplied {int(counts['before'].sum()):,} "
        f"measurements; {int(counts['after'].sum()):,} remain after provenance-based cleaning. "
        f"{int(counts['removed'].sum())} were removed and {len(missing)} source property cells were missing. "
        f"The log contains {len(duplicates):,} candidate matching-reading pairs, retained because "
        "different source cells may be genuine replicates. Counts represent pairs, not distinct samples.",
        "See [source, licence, download date and metadata evidence](../data/SOURCES.md) and "
        "[counts for every material/property before and after cleaning](cleaning_counts.csv). "
        "Exposure coordinates are elapsed hours, which are stress proxies, not radiant energy dose. "
        "PET backsheet hours (damp heat, 85 deg C, 85% RH, no irradiance) are stated in the package. "
        "PET film hours (ASTM G154 Cycle 4 cyclic QUV, UV-stabilized Tetoron HB3) come from the "
        "originating study, Gok et al. 2019, because the package omits the unit; see SOURCES.md.",
        table(accepted_table.rename(columns={"noise_floor": "same-dose within ±10%"})),
        "Same-dose spread uses apparent replicates, with no specimen IDs to establish physical "
        "independence. Low scores may reflect heterogeneous samples, paired/repeated readings, "
        "and measurement variation. They are not a proven irreducible error bound.",
        "### Excluded cohorts",
        table(excluded[["material", "property", "reason"]]),
        "Acrylic IrradTot units remain unreported in package metadata, and acrylic also lacks "
        "per-row grade/exposure conditions. Neither is guessed. Its real measurements and plots "
        "remain available in the database and EDA notebook.",
        "## Validation protocol",
        "Hold out ceil(20% of distinct exposure levels), capped so at least three levels train. "
        "All readings at a level receive the same role. Interpolation holds out evenly spaced "
        "interior levels; extrapolation holds out the highest levels. Actual splits:",
        table(splits),
        "Each held-out level is one exposure condition, not as many independent experiments as it has readings. "
        "PET film loses one sample per step by design, so its highest levels hold very few readings.",
        "The two protocols use separate fits. A row held out in one protocol may train the other; "
        "each model is evaluated only against its own disjoint holdout. Scaling, fitted parameters "
        "and GP kernel optimization use training data only. There is no hyperparameter search "
        "or held-out model selection. [Fixed specifications](MODELS.md), "
        "[all train/test assignments](split_assignments.csv) and "
        "[individual test predictions](test_predictions.csv) are reproducible evidence.",
        "The app reuses each **unchanged interpolation-trained artifact** ("
        + "; ".join(f"{r['Material']}: {r['Train readings']} readings at {r['Training levels']}"
                    for _, r in deployed.iterrows())
        + "). It never refits on that model's held-out measurements. "
        "Extrapolation performance comes from the separately fitted extrapolation benchmark; "
        "it is not direct validation of the deployed artifact beyond its training range.",
        "## Metrics and near-zero rule",
        "Within-10% means `abs(prediction - actual) <= 0.10 * abs(actual)`. The relative denominator "
        "excludes test values whose absolute magnitude is at most "
        "`max(1e-12, 0.01 * median(abs(training values)))`. This threshold is fitted only on "
        "training values and recorded per benchmark in `metrics.csv`. `n relative` states the "
        "actual denominator. MAE and RMSE include **all** test readings, including near-zero ones. "
        "Absolute errors retain the original property scale; unspecified units remain unknown.",
        "**Secondary absolute-tolerance metrics.** These are reported alongside the primary ±10% target, "
        "never instead of it, and do not change the reliability rule. Both are learned from each "
        "fit's training rows only. *Within ±10% of range*: `abs(error) <= 0.10 * (max - min of "
        "training values)`. This is the ±10% target scaled to how much the property changes, so it "
        "is not distorted near zero and is not lenient for properties that barely change. *Within "
        "replicate noise*: `abs(error) <= 2 * pooled within-level standard deviation of training "
        "replicates`, i.e. as close as a repeat measurement. Both are unavailable when the training "
        "data have no spread or no replicates.",
    ]
    for protocol in ("interpolation", "extrapolation"):
        subset = metrics[metrics["protocol"] == protocol]
        view = subset[["material", "property", "model", "status", "share_within_10pct", "share_within_range_tol",
                       "share_within_noise_tol", "mae", "rmse", "n_test", "n_relative", "n_near_zero"]].copy()
        for column in ("share_within_10pct", "share_within_range_tol", "share_within_noise_tol"):
            view[column] = pd.to_numeric(view[column], errors="coerce").map(lambda x: fmt(x, percent=True))
        for column in ("mae", "rmse"):
            view[column] = view[column].map(fmt)
        view.columns = ["Material", "Property", "Model", "Status", "Within ±10%", "Within ±10% of range",
                        "Within replicate noise", "MAE", "RMSE", "n test", "n relative", "n near zero"]
        sections.extend([f"## {protocol.capitalize()} test", table(view)])
    sections.extend(crossval_sections(directory))
    sections.extend(interval_sections(directory))
    failed = metrics[metrics["status"] != "ok"]
    warned = metrics[metrics["fit_warnings"].astype(str).str.len() > 0]
    sections.extend([
        "## Fit failures and warnings",
        f"{len(metrics)} benchmark rows; {len(failed)} failed fits/predictions; "
        f"{len(warned)} rows with fit warnings. Failures remain in the result tables.",
    ])
    if len(failed):
        sections.append(table(failed[["property", "model", "protocol", "error"]]))
    if len(warned):
        sections.append(table(warned[["property", "model", "protocol", "fit_warnings"]]))
    sections.extend([
        "## Reliability and limitations",
        "The app marks a model **unreliable** if either protocol has an unavailable or "
        "less-than-80% within-10% share, or the same-dose share is unavailable or less than 80%. "
        "This 80% warning threshold was fixed in advance; it does not redefine the ±10% accuracy "
        "target. Cohorts with same-dose shares below 80%: "
        + (", ".join(f"{r.material} {r.property}" for r in accepted.itertuples()
                     if pd.to_numeric(r.noise_floor) < 0.8) or "none") + ".",
        "A model is also **unreliable** if it does not beat the constant baseline (skill > 0) "
        "in both cross-validation schemes, or if that evidence is missing. This rule was added "
        "after the baseline check found that some ±10% passes, such as PET film ChainScission, "
        "were also achieved by a dose-blind constant. It can only add warnings, never remove them. "
        + reliable_summary(directory),
        "A dose outside the deployed model's training range, or a mismatch with its documented "
        "conditions, is **out of range**. Being inside a numerical range does not establish reliability. "
        "There is no verified transfer to outdoor exposure, other temperatures/humidities, "
        "other grades, formulations, additives or unmeasured engineering properties.",
        "Public data only; few materials; no complete formulation or additive information. "
        "The PET film grade is UV-stabilized Tetoron HB3; the study reports a benzoxazinone UV "
        "absorber from a single NMR sample, not a full commercial formulation. Repeated readings "
        "may be correlated, no specimen-independent validation is possible, and one or two held-out "
        "levels with few readings are weak evidence. Additional licensed data with "
        "physical specimen IDs, confirmed units/conditions and more exposure levels are needed. "
        "Industrial qualification has not been tested.",
        "**A screening estimate is not a replacement for physical testing.**",
        "## Reproduction",
        "Run `python -m src.pipeline` after installing `requirements.txt`. It rebuilds the database, "
        "EDA, benchmarks, this report and the executed notebook using the included raw archive. "
        "Run `python -m pytest -q` separately for correctness checks. The tested Python/package "
        "versions are in `environment.json`; `requirements-lock.txt` records this environment. "
        "Results may differ slightly across numerical library versions and platforms.",
    ])
    (directory / "RESULTS.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return metrics


if __name__ == "__main__":
    result = write_results()
    print(f"Wrote reports/RESULTS.md from {len(result)} actual benchmark rows")
