"""Invented fixtures check interval calibration separation and bookkeeping only."""
import math

import numpy as np
import pandas as pd
import pytest

import src.intervals as intervals
from src.intervals import conformal_halfwidth, run_intervals
from src.models import GROUP_COLUMNS


def test_conformal_quantile_rule():
    residuals = np.arange(1, 20, dtype=float)  # 19 values: ceil(20 * 0.9) = 18th smallest
    assert conformal_halfwidth(residuals) == 18.0
    assert conformal_halfwidth([1.0, 2.0, 3.0]) == math.inf  # ceil(4 * 0.9) = 4 > 3
    assert conformal_halfwidth([]) == math.inf


def _fixture():
    rows = []
    for d in range(0, 800, 100):
        for j in range(3):
            rows.append({"source_id": "fixture", "material": "Invented", "property": "P",
                         "exposure_type": "UV", "exposure_conditions": "", "dose_unit": "h", "unit": "",
                         "dose": float(d), "value": 2.0 + 0.01 * d + 0.05 * (j - 1),
                         "record_id": f"fixture:{d}:{j}"})
    data = pd.DataFrame(rows)
    return data, data[GROUP_COLUMNS].drop_duplicates().assign(eligible=True)


def test_calibration_never_sees_outer_test_level(tmp_path, monkeypatch):
    data, eligibility = _fixture()
    seen = []
    real = intervals.inner_residuals

    def spy(name, x, y, scheme):
        seen.append((scheme, set(x.reshape(-1))))
        return real(name, x, y, scheme)

    monkeypatch.setattr(intervals, "inner_residuals", spy)
    monkeypatch.setattr(intervals, "MODEL_NAMES", ("linear",))
    run_intervals(data, eligibility, tmp_path)
    predictions = pd.read_csv(tmp_path / "interval_predictions.csv")
    assert seen
    # Each calibration call corresponds to one outer fold in order; its test level must be absent.
    calls = iter(seen)
    for scheme in ("leave_one_level_out", "forward_chaining"):
        levels = sorted(predictions[(predictions["scheme"] == scheme)]["test_level"].unique())
        outer = list(intervals.level_folds(data["dose"].to_numpy(), scheme))
        for level, _, _ in outer:
            call_scheme, calibration_levels = next(calls)
            assert call_scheme == scheme
            assert level not in calibration_levels
            if scheme == "forward_chaining":
                assert max(calibration_levels) < level
        assert set(levels) <= {lvl for lvl, _, _ in outer}


def test_coverage_bookkeeping_and_skipped_folds(tmp_path, monkeypatch):
    data, eligibility = _fixture()
    monkeypatch.setattr(intervals, "MODEL_NAMES", ("linear", "gaussian_process"))
    summary = run_intervals(data, eligibility, tmp_path)
    predictions = pd.read_csv(tmp_path / "interval_predictions.csv")
    np.testing.assert_array_equal(
        predictions["covered"], (predictions["actual"] - predictions["predicted"]).abs() <= predictions["halfwidth"])
    assert set(summary["method"]) == {"conformal", "gp_posterior"}
    fc = summary[(summary["scheme"] == "forward_chaining") & (summary["method"] == "conformal")
                 & (summary["model"] == "linear")].iloc[0]
    # 8 levels x 3 readings: forward chaining tests 300..700. Testing 300 leaves 3 training levels
    # (no inner scheme); 400 and 500 give 3 and 6 inner residuals, fewer than the 9 a 90%
    # conformal quantile needs. Those three folds are skipped and counted, never filled in.
    assert fc["n_folds_skipped"] == 3 and fc["n_folds_evaluated"] == 2
    for _, row in summary[summary["n_test"] > 0].iterrows():
        subset = predictions[(predictions["scheme"] == row["scheme"]) & (predictions["model"] == row["model"])
                             & (predictions["method"] == row["method"])]
        assert row["coverage"] == pytest.approx(subset["covered"].mean())


def test_deployed_calibration_excludes_interpolation_holdout(tmp_path, monkeypatch):
    from src.evaluate import dose_split
    data, eligibility = _fixture()
    seen = []
    real = intervals.inner_residuals

    def spy(name, x, y, scheme):
        seen.append(set(x.reshape(-1)))
        return real(name, x, y, scheme)

    monkeypatch.setattr(intervals, "inner_residuals", spy)
    monkeypatch.setattr(intervals, "MODEL_NAMES", ("linear",))
    table = intervals.deployed_halfwidths(data, eligibility, tmp_path)
    _, held_out = dose_split(data.sort_values(["dose", "record_id"])["dose"].to_numpy(), "interpolation")
    held_levels = set(data.sort_values(["dose", "record_id"])["dose"].to_numpy()[held_out])
    assert seen and all(levels.isdisjoint(held_levels) for levels in seen)
    assert table.iloc[0]["status"] == "ok" and table.iloc[0]["halfwidth"] > 0


def test_deployed_calibration_unavailable_with_three_training_levels(tmp_path):
    data, eligibility = _fixture()
    data = data[data["dose"].isin([0.0, 100.0, 200.0, 300.0])]  # interpolation trains on 3 levels
    table = intervals.deployed_halfwidths(data, eligibility, tmp_path)
    assert table["status"].str.startswith("unavailable").all()
    assert table["halfwidth"].isna().all()
