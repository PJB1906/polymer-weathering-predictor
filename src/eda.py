"""Reproducible exploratory analysis; no measurements are changed or removed."""
from __future__ import annotations

import argparse
import hashlib
from contextlib import closing
from pathlib import Path
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
GROUP_COLUMNS = [
    "source_id", "material", "property", "exposure_type",
    "exposure_conditions", "dose_unit", "unit",
]
RELIABILITY_THRESHOLD = 0.80
MIN_MEASUREMENTS = 12
MIN_DOSE_LEVELS = 4
NEAR_ZERO_FRACTION = 0.01
NEAR_ZERO_ABSOLUTE = 1e-12


def load_measurements(db: Path | str) -> pd.DataFrame:
    """Load the complete measurement table without filling unknown metadata."""
    with closing(sqlite3.connect(db)) as connection:
        return pd.read_sql_query("SELECT * FROM measurements ORDER BY record_id", connection)


def _known(value: object) -> bool:
    return pd.notna(value) and str(value).strip() != ""


def _groups(frame: pd.DataFrame):
    return frame.groupby(GROUP_COLUMNS, dropna=False, sort=True)


def summarize(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return cohort summaries, eligibility, same-dose spread, and IQR flags.

    Same-dose readings are only a replicate proxy when specimen identities are
    unavailable. Relative noise-floor calculations exclude near-zero medians.
    These diagnostics use all data for description, never for fitting models.
    """
    missing = set(GROUP_COLUMNS + ["dose", "value"]) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing measurement columns: {sorted(missing)}")
    summaries, eligibility, replicates, outliers = [], [], [], []
    for key, group in _groups(frame):
        labels = dict(zip(GROUP_COLUMNS, key))
        values = pd.to_numeric(group["value"], errors="raise")
        doses = pd.to_numeric(group["dose"], errors="raise")
        valid = group.loc[values.notna() & doses.notna()].copy()
        n_levels = int(valid["dose"].nunique())
        scale = float(np.median(np.abs(values.dropna()))) if values.notna().any() else 0.0
        near_zero_threshold = max(NEAR_ZERO_ABSOLUTE, NEAR_ZERO_FRACTION * scale)
        relative_n = within_n = same_dose_n = near_zero_n = 0
        for dose, readings in valid.groupby("dose", sort=True):
            if len(readings) < 2:
                continue
            y = readings["value"].to_numpy(dtype=float)
            median = float(np.median(y))
            deviations = np.abs(y - median)
            near_zero = abs(median) <= near_zero_threshold
            within = int(np.count_nonzero(deviations <= 0.10 * abs(median)))
            same_dose_n += len(y)
            if near_zero:
                near_zero_n += len(y)
            else:
                relative_n += len(y)
                within_n += within
            replicates.append({
                **labels, "dose": dose, "n": len(y), "median": median,
                "std": float(np.std(y, ddof=1)), "min": float(y.min()),
                "max": float(y.max()), "mean_absolute_deviation": float(deviations.mean()),
                "max_absolute_deviation": float(deviations.max()),
                "near_zero_threshold": near_zero_threshold, "near_zero_median": near_zero,
                "within_10pct_n": None if near_zero else within,
                "within_10pct_share": None if near_zero else within / len(y),
                "replicate_status": "same-dose proxy; physical specimen identities unreported",
            })
        noise_floor = within_n / relative_n if relative_n else np.nan
        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        flags = (values < lower) | (values > upper)
        for index in group.index[flags]:
            row = group.loc[index]
            outliers.append({
                **labels, "record_id": row.get("record_id", index),
                "source_row": row.get("source_row", None), "dose": row["dose"],
                "value": row["value"], "iqr_lower": lower, "iqr_upper": upper,
                "action": "retained; IQR flag is descriptive, not evidence of error",
            })
        summary = {
            **labels, "rows": len(group), "usable_rows": len(valid),
            "dose_levels": n_levels, "dose_missing": int(doses.isna().sum()),
            "dose_min": valid["dose"].min(), "dose_max": valid["dose"].max(),
            "value_min": values.min(), "value_max": values.max(),
            "same_dose_rows": same_dose_n, "relative_noise_n": relative_n,
            "near_zero_excluded_rows": near_zero_n, "noise_floor": noise_floor,
            "near_zero_threshold": near_zero_threshold, "iqr_outlier_rows": int(flags.sum()),
        }
        summaries.append(summary)
        reasons = []
        if len(valid) < MIN_MEASUREMENTS:
            reasons.append(f"fewer than {MIN_MEASUREMENTS} measured rows with dose")
        if n_levels < MIN_DOSE_LEVELS:
            reasons.append(f"fewer than {MIN_DOSE_LEVELS} distinct dose levels")
        if not _known(labels["dose_unit"]):
            reasons.append("dose unit unreported; physical dose scale cannot be established")
        if not _known(labels["exposure_type"]):
            reasons.append("per-row exposure type unreported")
        eligibility.append({
            **summary, "eligible": not reasons,
            "reason": "; ".join(reasons) if reasons else "meets minimum data criteria; screening only",
        })
    return (
        pd.DataFrame(summaries), pd.DataFrame(eligibility),
        pd.DataFrame(replicates, columns=GROUP_COLUMNS + [
            "dose", "n", "median", "std", "min", "max", "mean_absolute_deviation",
            "max_absolute_deviation", "near_zero_threshold", "near_zero_median",
            "within_10pct_n", "within_10pct_share", "replicate_status",
        ]),
        pd.DataFrame(outliers, columns=GROUP_COLUMNS + [
            "record_id", "source_row", "dose", "value", "iqr_lower", "iqr_upper", "action",
        ]),
    )


def plot_groups(frame: pd.DataFrame, directory: Path) -> list[dict]:
    directory.mkdir(parents=True, exist_ok=True)
    manifest = []
    for key, group in _groups(frame):
        labels = dict(zip(GROUP_COLUMNS, key))
        group_id = hashlib.sha256(repr(key).encode("utf-8")).hexdigest()[:12]
        filename = f"dose_{group_id}.png"
        dose_unit = labels["dose_unit"] if _known(labels["dose_unit"]) else "unit unreported"
        unit = labels["unit"] if _known(labels["unit"]) else "unit unreported"
        exposure = labels["exposure_type"] if _known(labels["exposure_type"]) else "exposure unreported"
        fig, axis = plt.subplots(figsize=(7.5, 4.5), layout="constrained")
        axis.scatter(group["dose"], group["value"], s=24, alpha=0.65, color="#1b667a")
        axis.set(xlabel=f"Exposure coordinate ({dose_unit})", ylabel=f"{labels['property']} ({unit})",
                 title=f"{labels['material']} | {exposure}\n{labels['source_id']}")
        axis.grid(alpha=0.20)
        if not _known(labels["dose_unit"]):
            axis.text(0.02, 0.97, "Source coordinate only; physical units unverified",
                      transform=axis.transAxes, va="top", fontsize=8, color="#9b3016")
        fig.savefig(directory / filename, dpi=150)
        plt.close(fig)
        manifest.append({**labels, "figure": f"figures/{filename}"})
    # Group IDs hash cohort metadata, so a metadata change orphans old plots; remove only those.
    current = {Path(entry["figure"]).name for entry in manifest}
    for stale in directory.glob("dose_*.png"):
        if stale.name not in current:
            stale.unlink()
    return manifest


def run_eda(db: Path | str = ROOT / "data/processed/weathering.db",
            reports: Path | str = ROOT / "reports") -> dict[str, pd.DataFrame]:
    reports = Path(reports)
    reports.mkdir(parents=True, exist_ok=True)
    frame = load_measurements(db)
    if frame.empty:
        raise ValueError("The database contains no measurements; EDA cannot proceed.")
    summary, eligibility, replicates, outliers = summarize(frame)
    missingness = pd.DataFrame({
        "field": frame.columns,
        "missing_rows": [int((frame[c].isna() | frame[c].eq("")).sum()) for c in frame],
        "total_rows": len(frame),
    })
    missingness["missing_share"] = missingness["missing_rows"] / len(frame)
    outputs = {"eda_summary": summary, "eligibility": eligibility,
               "replicate_groups": replicates, "outliers": outliers, "missingness": missingness}
    for name, table in outputs.items():
        table.to_csv(reports / f"{name}.csv", index=False)
    pd.DataFrame(plot_groups(frame, reports / "figures")).to_csv(reports / "figure_manifest.csv", index=False)
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "data/processed/weathering.db")
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    outputs = run_eda(args.db, args.reports)
    eligible = outputs["eligibility"]
    print(f"EDA: {int(eligible['eligible'].sum())}/{len(eligible)} cohorts meet minimum modeling criteria.")
    print(eligible[["material", "property", "rows", "dose_levels", "eligible", "noise_floor", "reason"]].to_string(index=False))


if __name__ == "__main__":
    main()
