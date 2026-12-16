"""Dose-level held-out benchmarks. No model selection uses the benchmark tests."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sqlite3
import warnings
from contextlib import closing
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.models import DEFAULT_MODEL, GROUP_COLUMNS, MODEL_NAMES, MODEL_SPECIFICATIONS, make_model

RELATIVE_TOLERANCE = 0.10
NEAR_ZERO_TRAIN_MEDIAN_FRACTION = 0.01


class ModelFitError(RuntimeError):
    """Retain emitted warnings even when fitting or prediction fails."""

    def __init__(self, message: str, fit_warnings: list[str]):
        super().__init__(message)
        self.fit_warnings = fit_warnings


def group_id(key) -> str:
    payload = json.dumps(list(key), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def dose_split(doses, protocol: str) -> tuple[np.ndarray, np.ndarray]:
    """All readings at a dose stay together; at least three levels train."""
    doses = np.asarray(doses, dtype=float)
    if not np.isfinite(doses).all() or (doses < 0).any():
        raise ValueError("doses must be finite and nonnegative")
    levels = np.unique(doses)
    if len(levels) < 4:
        raise ValueError("at least four distinct dose levels are needed")
    n_test = min(max(1, math.ceil(0.2 * len(levels))), len(levels) - 3)
    if protocol == "extrapolation":
        test_levels = levels[-n_test:]
    elif protocol == "interpolation":
        interior = levels[1:-1]
        # Middle for one level; evenly spaced interior levels for larger data.
        indices = np.array([len(interior) // 2]) if n_test == 1 else np.linspace(
            0, len(interior) - 1, n_test, dtype=int,
        )
        test_levels = interior[indices]
    else:
        raise ValueError(f"unknown protocol: {protocol}")
    test_mask = np.isin(doses, test_levels)
    train_idx, test_idx = np.flatnonzero(~test_mask), np.flatnonzero(test_mask)
    if set(doses[train_idx]) & set(doses[test_idx]):
        raise AssertionError("dose-level leakage")
    if protocol == "interpolation" and not (
        doses[train_idx].min() < doses[test_idx].min()
        and doses[test_idx].max() < doses[train_idx].max()
    ):
        raise AssertionError("interpolation test doses must lie inside training range")
    if protocol == "extrapolation" and not doses[test_idx].min() > doses[train_idx].max():
        raise AssertionError("extrapolation test doses must exceed training range")
    return train_idx, test_idx


def near_zero_threshold(y_train) -> float:
    y_train = np.asarray(y_train, dtype=float)
    if y_train.size == 0 or not np.isfinite(y_train).all():
        raise ValueError("near-zero threshold needs finite training values")
    return max(1e-12, NEAR_ZERO_TRAIN_MEDIAN_FRACTION * float(np.median(np.abs(y_train))))


RANGE_TOLERANCE_FRACTION = 0.10
NOISE_TOLERANCE_MULTIPLIER = 2.0


def absolute_tolerances(x_train, y_train) -> dict:
    """Secondary absolute tolerances, learned from training rows only.

    * range: 10% of the training value range (max - min), the ±10% target scaled to how
      much the property actually changes, so it is not distorted near zero.
    * noise: 2 x pooled within-level standard deviation of training replicates, i.e. as close
      as a repeat measurement. None when no training level has two or more readings.
    """
    x = np.asarray(x_train, dtype=float).reshape(-1)
    y = np.asarray(y_train, dtype=float).reshape(-1)
    if x.shape != y.shape or y.size == 0 or not np.isfinite(y).all():
        raise ValueError("tolerances need equally sized finite training arrays")
    span = float(y.max() - y.min())
    numerator, dof = 0.0, 0
    for level in np.unique(x):
        values = y[x == level]
        if values.size >= 2:
            numerator += float(np.sum((values - values.mean()) ** 2))
            dof += values.size - 1
    pooled_sd = math.sqrt(numerator / dof) if dof else None
    return {
        "range_tolerance": RANGE_TOLERANCE_FRACTION * span if span > 0 else None,
        "noise_tolerance": NOISE_TOLERANCE_MULTIPLIER * pooled_sd if pooled_sd else None,
    }


def within_tolerances(absolute_error: float, tolerances: dict) -> dict:
    """Per-reading flags for the secondary tolerances; None when a tolerance is unavailable."""
    return {f"within_{name}_tol": (None if not tolerances.get(f"{name}_tolerance")
                                   else bool(absolute_error <= tolerances[f"{name}_tolerance"]))
            for name in ("range", "noise")}


def error_metrics(y_true, y_pred, threshold: float, tolerances: dict | None = None) -> dict:
    actual, prediction = np.asarray(y_true, dtype=float), np.asarray(y_pred, dtype=float)
    if actual.size == 0 or actual.shape != prediction.shape:
        raise ValueError("metrics require equally sized nonempty actual and predicted arrays")
    if not np.isfinite(actual).all() or not np.isfinite(prediction).all():
        raise ValueError("metrics require finite predictions and measurements")
    absolute = np.abs(prediction - actual)
    relative_ok = np.abs(actual) > threshold
    n_relative = int(relative_ok.sum())
    secondary = {}
    if tolerances is not None:
        for name in ("range", "noise"):
            tol = tolerances.get(f"{name}_tolerance")
            secondary[f"{name}_tolerance"] = tol
            secondary[f"share_within_{name}_tol"] = float(np.mean(absolute <= tol)) if tol else None
    return {**secondary,
        "n_test": int(actual.size),
        "n_relative": n_relative,
        "n_near_zero": int((~relative_ok).sum()),
        "near_zero_threshold": float(threshold),
        "share_within_10pct": float(np.mean(
            absolute[relative_ok] <= RELATIVE_TOLERANCE * np.abs(actual[relative_ok])
        )) if n_relative else None,
        "mae": float(absolute.mean()),
        "rmse": float(np.sqrt(np.mean((prediction - actual) ** 2))),
    }


def _fit_predict(name, x_train, y_train, x_test):
    model = make_model(name)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            model.fit(x_train, y_train)
            prediction = model.predict(x_test)
        except Exception as exc:
            messages = sorted({f"{w.category.__name__}: {w.message}" for w in caught})
            raise ModelFitError(f"{type(exc).__name__}: {exc}", messages) from exc
    messages = sorted({f"{w.category.__name__}: {w.message}" for w in caught})
    if not np.isfinite(prediction).all():
        raise ModelFitError("model produced nonfinite predictions", messages)
    return model, prediction, messages


def eligible_measurements(data: pd.DataFrame, eligibility: pd.DataFrame) -> pd.DataFrame:
    """Return measurements of eligible cohorts only, with numeric dose and value.

    Eligibility is a source/data sufficiency gate, never a performance gate.
    """
    data = data.copy()
    eligibility = eligibility.copy()
    for column in GROUP_COLUMNS:
        data[column] = data[column].fillna("").astype(str)
        eligibility[column] = eligibility[column].fillna("").astype(str)
    if "eligible" not in eligibility:
        raise ValueError("eligibility table must contain eligible")
    eligible_mask = eligibility["eligible"].astype(str).str.lower().isin(["true", "1"])
    allowed = eligibility.loc[eligible_mask, GROUP_COLUMNS].drop_duplicates()
    if allowed.empty:
        raise ValueError("no groups passed documented modeling eligibility")
    selected = data.merge(allowed, on=GROUP_COLUMNS, how="inner", validate="many_to_one")
    if selected.empty:
        raise ValueError("eligible group keys do not match any measurements")
    selected["dose"] = pd.to_numeric(selected["dose"], errors="raise")
    selected["value"] = pd.to_numeric(selected["value"], errors="raise")
    if not np.isfinite(selected[["dose", "value"]].to_numpy(dtype=float)).all():
        raise ValueError("eligible data must have finite doses and measurements")
    return selected


def run_evaluation(data: pd.DataFrame, eligibility: pd.DataFrame, output_dir: Path) -> dict:
    """Write benchmark evidence; deploy the interpolation-trained artifact unchanged.

    All hyperparameters and both split policies are declared above before fitting.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    artifact_dir = output_dir / "models"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    selected = eligible_measurements(data, eligibility)
    metric_rows, predictions, assignments, catalog_entries = [], [], [], []

    for key, group in selected.groupby(GROUP_COLUMNS, sort=True, dropna=False):
        group = group.sort_values(["dose", "record_id"], kind="stable").reset_index(drop=True)
        gid = group_id(key)
        metadata = dict(zip(GROUP_COLUMNS, key))
        x = group[["dose"]].to_numpy(dtype=float)
        y = group["value"].to_numpy(dtype=float)
        benchmark = {name: {} for name in MODEL_NAMES}
        for protocol in ("interpolation", "extrapolation"):
            train_idx, test_idx = dose_split(x.reshape(-1), protocol)
            threshold = near_zero_threshold(y[train_idx])
            tolerances = absolute_tolerances(x[train_idx], y[train_idx])
            train_range = {
                "train_min": float(x[train_idx].min()), "train_max": float(x[train_idx].max()),
                "n_train": len(train_idx), "train_dose_levels": len(np.unique(x[train_idx])),
                "test_min": float(x[test_idx].min()), "test_max": float(x[test_idx].max()),
                "test_dose_levels": len(np.unique(x[test_idx])),
            }
            for role, indices in (("train", train_idx), ("test", test_idx)):
                for i in indices:
                    assignments.append({
                        "group_id": gid, **metadata, "protocol": protocol, "role": role,
                        "record_id": group.iloc[i]["record_id"], "dose": float(x[i, 0]),
                    })
            for name in MODEL_NAMES:
                row = {"group_id": gid, **metadata, "protocol": protocol, "model": name, **train_range}
                try:
                    model, predicted, fit_warnings = _fit_predict(name, x[train_idx], y[train_idx], x[test_idx])
                    row.update(error_metrics(y[test_idx], predicted, threshold, tolerances))
                    row.update(status="ok", error="", fit_warnings=" | ".join(fit_warnings))
                    artifact = artifact_dir / f"{gid}_{name}_{protocol}.joblib"
                    joblib.dump(model, artifact)
                    row["benchmark_artifact"] = artifact.name
                    for i, pred in zip(test_idx, predicted):
                        actual = float(y[i])
                        ae = abs(float(pred) - actual)
                        near_zero = abs(actual) <= threshold
                        predictions.append({
                            "group_id": gid, **metadata, "protocol": protocol, "model": name,
                            "record_id": group.iloc[i]["record_id"], "dose": float(x[i, 0]),
                            "actual": actual, "predicted": float(pred), "absolute_error": ae,
                            "near_zero": near_zero,
                            "relative_error": None if near_zero else ae / abs(actual),
                            "within_10pct": None if near_zero else ae <= RELATIVE_TOLERANCE * abs(actual),
                            **within_tolerances(ae, tolerances),
                        })
                except Exception as exc:  # A failed model is evidence, never silently omitted.
                    row.update(
                        status="failed", error=f"{type(exc).__name__}: {exc}",
                        fit_warnings=" | ".join(getattr(exc, "fit_warnings", [])),
                        n_test=len(test_idx), n_relative=int((np.abs(y[test_idx]) > threshold).sum()),
                        n_near_zero=int((np.abs(y[test_idx]) <= threshold).sum()),
                        near_zero_threshold=threshold,
                        share_within_10pct=None, mae=None, rmse=None, benchmark_artifact="",
                        range_tolerance=tolerances["range_tolerance"], share_within_range_tol=None,
                        noise_tolerance=tolerances["noise_tolerance"], share_within_noise_tol=None,
                    )
                metric_rows.append(row)
                benchmark[name][protocol] = {k: v for k, v in row.items() if k not in GROUP_COLUMNS}

        for name in MODEL_NAMES:
            deployed = benchmark[name]["interpolation"]
            entry = {
                "group_id": gid, "group": metadata, "model": name,
                "specification": MODEL_SPECIFICATIONS[name],
                "training_min": deployed["train_min"], "training_max": deployed["train_max"],
                "n_training": deployed["n_train"], "training_dose_levels": deployed["train_dose_levels"],
                "deployment_protocol": "interpolation",
                "refit_policy": "No all-data refit; deploy unchanged interpolation benchmark artifact, preserving that test holdout",
                "benchmarks": benchmark[name],
                "status": deployed["status"], "artifact": deployed["benchmark_artifact"],
                "fit_warnings": deployed["fit_warnings"].split(" | ") if deployed["fit_warnings"] else [],
                "error": deployed["error"],
            }
            catalog_entries.append(entry)

    pd.DataFrame(metric_rows).to_csv(output_dir / "metrics.csv", index=False)
    pd.DataFrame(predictions).to_csv(output_dir / "test_predictions.csv", index=False)
    pd.DataFrame(assignments).to_csv(output_dir / "split_assignments.csv", index=False)
    catalog = {
        "schema_version": 1, "default_model": DEFAULT_MODEL,
        "model_selection": "No held-out model selection; default linear baseline declared before evaluation",
        "relative_tolerance": RELATIVE_TOLERANCE,
        "near_zero_rule": "abs(test value) <= max(1e-12, 0.01*median(abs(training values))) is excluded only from relative-error share",
        "split_rule": "Hold out ceil(20% of distinct doses), limited to retain >=3 training levels; interior vs highest doses",
        "models": catalog_entries,
    }
    (artifact_dir / "catalog.json").write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    return catalog


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/processed/weathering.db"))
    parser.add_argument("--eligibility", type=Path, default=Path("reports/eligibility.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database)) as connection:
        data = pd.read_sql_query("SELECT * FROM measurements", connection)
    eligibility = pd.read_csv(args.eligibility, keep_default_na=False)
    catalog = run_evaluation(data, eligibility, args.output_dir)
    print(f"Evaluated {len(catalog['models'])} group/model combinations; evidence in {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
