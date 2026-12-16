"""Small invented fixtures are confined to tests."""
import numpy as np
import pandas as pd
import pytest

from src.eda import GROUP_COLUMNS, summarize


def measurements(doses, values, **changes):
    labels = dict(zip(GROUP_COLUMNS, ["fixture", "PET backsheet", "YI", "damp heat", "fixture conditions", "h", "1"]))
    labels.update(changes)
    return pd.DataFrame([{**labels, "record_id": i + 1, "dose": dose, "value": value}
                         for i, (dose, value) in enumerate(zip(doses, values))])


def test_noise_floor_is_weighted_by_readings_and_excludes_singletons():
    frame = measurements([0, 0, 1, 1, 1, 2], [90, 110, 100, 100, 140, 999])
    summary, _, groups, _ = summarize(frame)
    assert summary.iloc[0]["same_dose_rows"] == 5
    assert summary.iloc[0]["relative_noise_n"] == 5
    assert summary.iloc[0]["noise_floor"] == pytest.approx(4 / 5)
    assert len(groups) == 2


def test_negative_group_median_uses_absolute_denominator():
    frame = measurements([0, 0], [-10, -11])
    summary, _, groups, _ = summarize(frame)
    assert summary.iloc[0]["noise_floor"] == 1.0
    assert not groups.iloc[0]["near_zero_median"]


def test_near_zero_groups_report_absolute_spread_without_relative_score():
    frame = measurements([0, 0, 1, 1], [-0.001, 0.001, 100, 110])
    summary, _, groups, _ = summarize(frame)
    assert groups.iloc[0]["near_zero_median"]
    assert pd.isna(groups.iloc[0]["within_10pct_share"])
    assert groups.iloc[0]["max_absolute_deviation"] == pytest.approx(0.001)
    assert summary.iloc[0]["near_zero_excluded_rows"] == 2
    assert summary.iloc[0]["relative_noise_n"] == 2
    assert summary.iloc[0]["noise_floor"] == 1.0


def test_no_replicates_does_not_claim_perfect_noise_floor():
    summary, _, groups, _ = summarize(measurements([0, 1], [2, 3]))
    assert np.isnan(summary.iloc[0]["noise_floor"])
    assert groups.empty


def test_known_units_and_exposure_are_required_for_eligibility():
    frame = measurements([0, 1, 2, 3] * 3, [2, 3, 4, 5] * 3)
    _, eligible, _, _ = summarize(frame)
    assert eligible.iloc[0]["eligible"]
    for field in ["dose_unit", "exposure_type"]:
        altered = frame.copy()
        altered[field] = None
        _, rejected, _, _ = summarize(altered)
        assert not rejected.iloc[0]["eligible"]
        assert "unreported" in rejected.iloc[0]["reason"]


def test_insufficient_rows_or_levels_are_excluded():
    _, eligible, _, _ = summarize(measurements([0, 1, 2], [1, 2, 3]))
    assert not eligible.iloc[0]["eligible"]
    assert "12" in eligible.iloc[0]["reason"]
    assert "4" in eligible.iloc[0]["reason"]


def test_iqr_flags_preserve_all_original_measurements():
    frame = measurements([0, 1, 2, 3, 4], [10, 10, 10, 10, 100])
    original = frame.copy(deep=True)
    summary, _, _, outliers = summarize(frame)
    assert len(outliers) == 1
    assert summary.iloc[0]["rows"] == 5
    assert "retained" in outliers.iloc[0]["action"]
    pd.testing.assert_frame_equal(frame, original)


def test_units_and_conditions_are_never_pooled():
    first = measurements([0, 0], [10, 11])
    second = measurements([0, 0], [100, 110], dose_unit="J/m2")
    third = measurements([0, 0], [1000, 1100], exposure_conditions="different conditions")
    summary, _, groups, _ = summarize(pd.concat([first, second, third], ignore_index=True))
    assert len(summary) == 3
    assert len(groups) == 3
    assert groups["n"].tolist() == [2, 2, 2]


def test_unknown_metadata_is_retained_as_a_separate_group():
    frame = measurements([0, 0], [10, 11], exposure_type=None, dose_unit=None)
    summary, eligible, _, _ = summarize(frame)
    assert len(summary) == 1
    assert pd.isna(summary.iloc[0]["dose_unit"])
    assert not eligible.iloc[0]["eligible"]
