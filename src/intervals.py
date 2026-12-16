"""90% prediction intervals and their held-out coverage, using whole exposure levels.

Fixed method, declared before fitting:

* Conformal (all models): for each outer cross-validation fold, the model is
  cross-validated again *inside that fold's training levels* with the same scheme
  (leave one level out, or forward chaining). The 90% half-width is the split-conformal
  quantile of those inner absolute errors, the ceil((n+1)*0.9)-th smallest. The outer
  held-out readings never touch the interval; they only measure its coverage.
* Gaussian-process posterior: prediction +/- 1.645 * predictive std from the outer fit.

Readings at one level are correlated (shared exposure step), so the exchangeability
behind conformal guarantees does not strictly hold. Coverage is therefore measured,
never assumed. Folds with too few training levels for inner calibration are skipped
and counted.
"""
from __future__ import annotations

import argparse
import math
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

from src.crossval import SCHEMES, level_folds
from src.evaluate import RELATIVE_TOLERANCE, _fit_predict, eligible_measurements, group_id
from src.models import GROUP_COLUMNS, MODEL_NAMES

NOMINAL_COVERAGE = 0.90
GP_Z = 1.6448536269514722  # standard normal 95th percentile, for a central 90% interval


def conformal_halfwidth(abs_residuals, coverage: float = NOMINAL_COVERAGE) -> float:
    """Split-conformal quantile; infinite when there are too few residuals."""
    r = np.sort(np.asarray(abs_residuals, dtype=float))
    if r.size == 0 or not np.isfinite(r).all():
        return math.inf
    k = math.ceil((r.size + 1) * coverage)
    return float(r[k - 1]) if k <= r.size else math.inf


def inner_residuals(name: str, x, y, scheme: str) -> np.ndarray:
    """Absolute errors from re-running the scheme within the given training data only."""
    residuals = []
    for _, train, test in level_folds(x.reshape(-1), scheme):
        _, predicted, _ = _fit_predict(name, x[train], y[train], x[test])
        residuals.extend(np.abs(predicted - y[test]))
    return np.asarray(residuals, dtype=float)


def _row(metadata, scheme, model, method, frame, skipped, failed):
    row = {**metadata, "scheme": scheme, "model": model, "method": method,
           "nominal_coverage": NOMINAL_COVERAGE, "n_folds_evaluated": int(frame["test_level"].nunique()) if len(frame) else 0,
           "n_folds_skipped": skipped, "n_folds_failed": failed, "n_test": int(len(frame))}
    if len(frame):
        nonzero = frame["actual"].abs() > 0
        row.update(
            coverage=float(frame["covered"].mean()),
            mean_halfwidth=float(frame["halfwidth"].mean()),
            median_relative_halfwidth=float((frame.loc[nonzero, "halfwidth"] / frame.loc[nonzero, "actual"].abs()).median()),
            share_interval_within_10pct=float(
                (frame["halfwidth"] <= RELATIVE_TOLERANCE * frame["predicted"].abs()).mean()),
        )
    else:
        row.update(coverage=None, mean_halfwidth=None, median_relative_halfwidth=None,
                   share_interval_within_10pct=None)
    return row


def run_intervals(data: pd.DataFrame, eligibility: pd.DataFrame, output_dir: Path) -> pd.DataFrame:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    selected = eligible_measurements(data, eligibility)
    records, rows = [], []
    for key, group in selected.groupby(GROUP_COLUMNS, sort=True, dropna=False):
        group = group.sort_values(["dose", "record_id"], kind="stable").reset_index(drop=True)
        gid, metadata = group_id(key), {"group_id": group_id(key), **dict(zip(GROUP_COLUMNS, key))}
        x = group[["dose"]].to_numpy(dtype=float)
        y = group["value"].to_numpy(dtype=float)
        for scheme in SCHEMES:
            outer = list(level_folds(x.reshape(-1), scheme))
            for name in MODEL_NAMES:
                methods = ["conformal"] + (["gp_posterior"] if name == "gaussian_process" else [])
                skipped = {m: 0 for m in methods}
                failed = {m: 0 for m in methods}
                start = len(records)
                for level, train, test in outer:
                    try:
                        model, predicted, _ = _fit_predict(name, x[train], y[train], x[test])
                    except Exception:
                        for m in methods:
                            failed[m] += 1
                        continue
                    halfwidths = {}
                    try:
                        q = conformal_halfwidth(inner_residuals(name, x[train], y[train], scheme))
                        if math.isfinite(q):
                            halfwidths["conformal"] = np.full(len(test), q)
                        else:
                            skipped["conformal"] += 1
                    except ValueError:  # too few training levels for an inner scheme
                        skipped["conformal"] += 1
                    except Exception:
                        failed["conformal"] += 1
                    if name == "gaussian_process":
                        _, std = model.predict(x[test], return_std=True)
                        halfwidths["gp_posterior"] = GP_Z * np.asarray(std, dtype=float)
                    for method, hw in halfwidths.items():
                        for i, pred, h in zip(test, predicted, hw):
                            actual = float(y[i])
                            records.append({
                                "group_id": gid, "material": metadata["material"], "property": metadata["property"],
                                "scheme": scheme, "model": name, "method": method, "test_level": level,
                                "record_id": group.iloc[i]["record_id"], "actual": actual,
                                "predicted": float(pred), "halfwidth": float(h),
                                "lower": float(pred - h), "upper": float(pred + h),
                                "covered": bool(abs(actual - pred) <= h),
                            })
                block = pd.DataFrame(records[start:])
                for method in methods:
                    frame = block[block["method"] == method] if len(block) else block
                    rows.append(_row(metadata, scheme, name, method, frame, skipped[method], failed[method]))
    summary = pd.DataFrame(rows)
    summary.to_csv(output_dir / "interval_metrics.csv", index=False)
    pd.DataFrame(records).to_csv(output_dir / "interval_predictions.csv", index=False)
    return summary


def deployed_halfwidths(data: pd.DataFrame, eligibility: pd.DataFrame, output_dir: Path) -> pd.DataFrame:
    """Conformal 90% half-width for each deployed (interpolation-trained) app model.

    Calibration uses leave-one-level-out *within the deployed model's training rows only*,
    so the interpolation held-out level stays untouched. Too few levels or residuals is
    recorded as unavailable, never filled in.
    """
    from src.evaluate import dose_split

    selected = eligible_measurements(data, eligibility)
    rows = []
    for key, group in selected.groupby(GROUP_COLUMNS, sort=True, dropna=False):
        group = group.sort_values(["dose", "record_id"], kind="stable").reset_index(drop=True)
        gid = group_id(key)
        x = group[["dose"]].to_numpy(dtype=float)
        y = group["value"].to_numpy(dtype=float)
        train, _ = dose_split(x.reshape(-1), "interpolation")
        levels = len(np.unique(x[train]))
        for name in MODEL_NAMES:
            row = {"group_id": gid, "material": key[1], "property": key[2], "model": name,
                   "calibration": "leave-one-level-out within deployed training rows",
                   "training_levels": levels, "nominal_coverage": NOMINAL_COVERAGE}
            try:
                residuals = inner_residuals(name, x[train], y[train], "leave_one_level_out")
            except ValueError:
                rows.append({**row, "n_residuals": 0, "halfwidth": None,
                             "status": "unavailable: fewer than 4 training levels"})
                continue
            except Exception as exc:
                rows.append({**row, "n_residuals": 0, "halfwidth": None,
                             "status": f"failed: {type(exc).__name__}"})
                continue
            q = conformal_halfwidth(residuals)
            rows.append({**row, "n_residuals": int(residuals.size),
                         "halfwidth": q if math.isfinite(q) else None,
                         "status": "ok" if math.isfinite(q) else "unavailable: fewer than 9 calibration residuals"})
    frame = pd.DataFrame(rows)
    frame.to_csv(Path(output_dir) / "deployed_intervals.csv", index=False)
    return frame


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/processed/weathering.db"))
    parser.add_argument("--eligibility", type=Path, default=Path("reports/eligibility.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database)) as connection:
        data = pd.read_sql_query("SELECT * FROM measurements", connection)
    eligibility = pd.read_csv(args.eligibility, keep_default_na=False)
    summary = run_intervals(data, eligibility, args.output_dir)
    deployed = deployed_halfwidths(data, eligibility, args.output_dir)
    print(f"Interval rows: {len(summary)}; evaluated: {int(summary['n_test'].gt(0).sum())}; "
          f"deployed intervals available: {int(deployed['status'].eq('ok').sum())}/{len(deployed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
