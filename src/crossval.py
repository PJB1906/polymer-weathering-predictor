"""Repeated whole-level cross-validation with a constant reference baseline.

Two fixed schemes, declared before fitting and never used to choose a model:

* leave_one_level_out: each interior exposure level is held out once; all other
  levels train. Every test level lies strictly inside the training range.
* forward_chaining: for each level from the fourth upward, train on all lower
  levels and test on that level (one-step-ahead extrapolation).

All readings at a level share one role. Every learned quantity, including the
near-zero threshold and the baseline mean, comes from that fold's training rows.
The deployed app models and the original two protocols are unaffected.
"""
from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

from src.evaluate import (
    RELATIVE_TOLERANCE, _fit_predict, absolute_tolerances, eligible_measurements, group_id,
    near_zero_threshold, within_tolerances,
)
from src.models import BASELINE_MODEL, GROUP_COLUMNS, MODEL_NAMES

SCHEMES = ("leave_one_level_out", "forward_chaining")
CV_MODELS = (*MODEL_NAMES, BASELINE_MODEL)
MIN_TRAIN_LEVELS = 3


def level_folds(doses, scheme: str):
    """Yield (held-out level, train indices, test indices) with whole levels kept together."""
    doses = np.asarray(doses, dtype=float)
    if not np.isfinite(doses).all() or (doses < 0).any():
        raise ValueError("doses must be finite and nonnegative")
    levels = np.unique(doses)
    if len(levels) < MIN_TRAIN_LEVELS + 1:
        raise ValueError("at least four distinct dose levels are needed")
    if scheme == "leave_one_level_out":
        test_levels = levels[1:-1]
    elif scheme == "forward_chaining":
        test_levels = levels[MIN_TRAIN_LEVELS:]
    else:
        raise ValueError(f"unknown scheme: {scheme}")
    for level in test_levels:
        test_mask = doses == level
        train_mask = ~test_mask if scheme == "leave_one_level_out" else doses < level
        train_idx, test_idx = np.flatnonzero(train_mask), np.flatnonzero(test_mask)
        train_levels = np.unique(doses[train_idx])
        if level in train_levels:
            raise AssertionError("dose-level leakage")
        if len(train_levels) < MIN_TRAIN_LEVELS:
            raise AssertionError("fold has too few training levels")
        if scheme == "leave_one_level_out" and not train_levels.min() < level < train_levels.max():
            raise AssertionError("leave-one-level-out test level must lie inside the training range")
        if scheme == "forward_chaining" and not level > train_levels.max():
            raise AssertionError("forward-chaining test level must exceed all training levels")
        yield float(level), train_idx, test_idx


def _flag_share(flags) -> float | None:
    """Share of True among available flags; None if every fold lacked that tolerance."""
    if flags is None:
        return None
    known = flags.dropna()
    return float(known.astype(bool).mean()) if len(known) else None


def summarize_predictions(frame: pd.DataFrame) -> dict:
    """Pool fold predictions; each reading carries its own fold's near-zero flag."""
    if frame.empty:
        return {"n_test": 0, "n_relative": 0, "n_near_zero": 0, "share_within_10pct": None,
                "share_within_range_tol": None, "share_within_noise_tol": None, "mae": None, "rmse": None}
    error = frame["predicted"] - frame["actual"]
    relative = frame.loc[~frame["near_zero"]]
    return {
        "n_test": int(len(frame)),
        "n_relative": int(len(relative)),
        "n_near_zero": int(frame["near_zero"].sum()),
        "share_within_10pct": float(relative["within_10pct"].astype(bool).mean()) if len(relative) else None,
        **{f"share_within_{name}_tol": _flag_share(frame.get(f"within_{name}_tol"))
           for name in ("range", "noise")},
        "mae": float(error.abs().mean()),
        "rmse": float(np.sqrt(np.mean(error ** 2))),
    }


def run_crossval(data: pd.DataFrame, eligibility: pd.DataFrame, output_dir: Path) -> pd.DataFrame:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    selected = eligible_measurements(data, eligibility)
    predictions, folds = [], []
    for key, group in selected.groupby(GROUP_COLUMNS, sort=True, dropna=False):
        group = group.sort_values(["dose", "record_id"], kind="stable").reset_index(drop=True)
        gid, metadata = group_id(key), dict(zip(GROUP_COLUMNS, key))
        x = group[["dose"]].to_numpy(dtype=float)
        y = group["value"].to_numpy(dtype=float)
        for scheme in SCHEMES:
            for level, train_idx, test_idx in level_folds(x.reshape(-1), scheme):
                threshold = near_zero_threshold(y[train_idx])
                tolerances = absolute_tolerances(x[train_idx], y[train_idx])
                for name in CV_MODELS:
                    fold = {"group_id": gid, **metadata, "scheme": scheme, "model": name,
                            "test_level": level, "n_train": len(train_idx), "n_test": len(test_idx),
                            "train_levels": len(np.unique(x[train_idx])), "near_zero_threshold": threshold}
                    try:
                        _, predicted, fit_warnings = _fit_predict(name, x[train_idx], y[train_idx], x[test_idx])
                    except Exception as exc:  # A failed fold is evidence, never silently dropped.
                        fold.update(status="failed", error=f"{type(exc).__name__}: {exc}",
                                    fit_warnings=" | ".join(getattr(exc, "fit_warnings", [])))
                        folds.append(fold)
                        continue
                    fold.update(status="ok", error="", fit_warnings=" | ".join(fit_warnings))
                    folds.append(fold)
                    for i, pred in zip(test_idx, predicted):
                        actual = float(y[i])
                        ae = abs(float(pred) - actual)
                        near_zero = abs(actual) <= threshold
                        predictions.append({
                            "group_id": gid, **metadata, "scheme": scheme, "model": name,
                            "test_level": level, "record_id": group.iloc[i]["record_id"],
                            "actual": actual, "predicted": float(pred), "absolute_error": ae,
                            "near_zero": near_zero,
                            "within_10pct": None if near_zero else ae <= RELATIVE_TOLERANCE * abs(actual),
                            **within_tolerances(ae, tolerances),
                        })
    predictions = pd.DataFrame(predictions)
    folds = pd.DataFrame(folds)
    rows = []
    for (gid, scheme), fold_group in folds.groupby(["group_id", "scheme"], sort=False):
        group_predictions = predictions[(predictions["group_id"] == gid) & (predictions["scheme"] == scheme)]
        baseline = group_predictions[group_predictions["model"] == BASELINE_MODEL]
        baseline = baseline.set_index("record_id")["absolute_error"]
        metadata = fold_group.iloc[0][GROUP_COLUMNS].to_dict()
        for name in CV_MODELS:
            model_folds = fold_group[fold_group["model"] == name]
            own = group_predictions[group_predictions["model"] == name]
            row = {"group_id": gid, **metadata, "scheme": scheme, "model": name,
                   "n_folds": int(len(model_folds)),
                   "n_failed_folds": int((model_folds["status"] != "ok").sum()),
                   "test_levels": ", ".join(f"{v:g}" for v in sorted(model_folds["test_level"])),
                   **summarize_predictions(own)}
            # Skill compares MAE on exactly the readings this model predicted.
            if len(own):
                reference = baseline.loc[own["record_id"]].mean()
                row["baseline_mae_same_points"] = float(reference)
                row["mae_skill_vs_baseline"] = (
                    float(1.0 - row["mae"] / reference) if reference > 0 else None
                )
            else:
                row["baseline_mae_same_points"] = None
                row["mae_skill_vs_baseline"] = None
            rows.append(row)
    summary = pd.DataFrame(rows)
    summary.to_csv(output_dir / "cv_metrics.csv", index=False)
    folds.to_csv(output_dir / "cv_folds.csv", index=False)
    predictions.to_csv(output_dir / "cv_predictions.csv", index=False)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/processed/weathering.db"))
    parser.add_argument("--eligibility", type=Path, default=Path("reports/eligibility.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database)) as connection:
        data = pd.read_sql_query("SELECT * FROM measurements", connection)
    eligibility = pd.read_csv(args.eligibility, keep_default_na=False)
    summary = run_crossval(data, eligibility, args.output_dir)
    print(f"Cross-validated {summary['group_id'].nunique()} cohorts x {len(SCHEMES)} schemes x {len(CV_MODELS)} models")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
