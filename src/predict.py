"""Inference from saved benchmark artifacts; this module never fits a model."""
from __future__ import annotations

import json
import math
from pathlib import Path

import joblib
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
RELIABILITY_THRESHOLD = 0.80


def load_catalog(path: Path | str = ROOT / "reports/models/catalog.json") -> dict:
    catalog = json.loads(Path(path).read_text(encoding="utf-8"))
    if catalog.get("schema_version") != 1 or not isinstance(catalog.get("models"), list):
        raise ValueError("Model catalog has an unsupported format; rebuild the pipeline.")
    return catalog


def artifact_path(entry: dict, models_dir: Path | str = ROOT / "reports/models") -> Path:
    filename = entry.get("artifact", "")
    if not filename or Path(filename).name != filename or "/" in filename or "\\" in filename:
        raise ValueError("The catalog does not name a local model artifact.")
    if entry.get("deployment_protocol") != "interpolation":
        raise ValueError("The app requires the unchanged interpolation benchmark artifact.")
    if entry.get("status") != "ok":
        raise ValueError(f"This model is unavailable: {entry.get('error', 'fit failed')}")
    return Path(models_dir) / filename


def predict_values(entry: dict, doses, models_dir: Path | str = ROOT / "reports/models") -> np.ndarray:
    """Load a saved estimator and call predict only; never refit or normalize here."""
    x = np.asarray(doses, dtype=float).reshape(-1)
    if not x.size or not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("Exposure inputs must be finite, nonnegative numbers.")
    estimator = joblib.load(artifact_path(entry, models_dir))
    prediction = np.asarray(estimator.predict(x.reshape(-1, 1)), dtype=float).reshape(-1)
    if prediction.shape != x.shape or not np.isfinite(prediction).all():
        raise ValueError("The saved model returned invalid predictions.")
    return prediction


def _share(value) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) and 0 <= number <= 1 else None


def assess_prediction(entry: dict, dose: float, noise_floor: float | None,
                      conditions_match: bool = True, prediction: float | None = None,
                      threshold: float = RELIABILITY_THRESHOLD) -> dict:
    """Apply declared range, reliability and near-zero flags without model fitting."""
    dose = float(dose)
    if not math.isfinite(dose) or dose < 0:
        raise ValueError("Exposure input must be finite and nonnegative.")
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Reliability threshold must be between zero and one.")
    range_reasons, reliability_reasons, cautions = [], [], []
    lower, upper = float(entry["training_min"]), float(entry["training_max"])
    if dose < lower or dose > upper:
        range_reasons.append(f"Exposure {dose:g} is outside the deployed model's training range [{lower:g}, {upper:g}].")
    if not conditions_match:
        range_reasons.append("The exposure conditions differ from the published training conditions.")
    for protocol in ("interpolation", "extrapolation"):
        benchmark = entry.get("benchmarks", {}).get(protocol, {})
        share = _share(benchmark.get("share_within_10pct"))
        if benchmark.get("status") != "ok" or share is None:
            reliability_reasons.append(f"{protocol.capitalize()} held-out performance is unavailable.")
        elif share < threshold:
            reliability_reasons.append(f"{protocol.capitalize()} share within +/-10% is {share:.1%}, below {threshold:.0%}.")
        if benchmark.get("n_near_zero", 0):
            cautions.append(f"{protocol.capitalize()}: {benchmark['n_near_zero']} near-zero test values are excluded from relative-error share; MAE/RMSE include them.")
        if benchmark.get("test_dose_levels", 0) <= 1:
            cautions.append(f"{protocol.capitalize()} benchmark covers only one held-out exposure level.")
        warnings = benchmark.get("fit_warnings")
        if warnings:
            cautions.append(f"{protocol.capitalize()} fitting warning: {warnings}")
    noise = _share(noise_floor)
    if noise is None:
        reliability_reasons.append("The same-dose replicate-proxy share is unavailable.")
    elif noise < threshold:
        reliability_reasons.append(f"Same-dose replicate-proxy share is {noise:.1%}, below {threshold:.0%}.")
    near_zero_threshold = float(entry.get("benchmarks", {}).get("interpolation", {}).get("near_zero_threshold", 1e-12))
    near_zero = prediction is not None and abs(float(prediction)) <= near_zero_threshold
    if near_zero:
        cautions.append(f"The prediction is near zero (absolute threshold {near_zero_threshold:g}); relative error is unstable. Refer to absolute held-out errors.")
    return {
        "out_of_range": bool(range_reasons), "range_reasons": range_reasons,
        "unreliable": bool(reliability_reasons), "reliability_reasons": reliability_reasons,
        "near_zero_prediction": near_zero, "near_zero_threshold": near_zero_threshold,
        "threshold": threshold, "cautions": cautions,
    }
