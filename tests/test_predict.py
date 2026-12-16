"""Small invented metadata fixtures test inference policy, never production data."""
import copy

import numpy as np
import pytest

from src.predict import artifact_path, assess_prediction, predict_values


@pytest.fixture
def entry():
    benchmark = {"status": "ok", "share_within_10pct": 0.9, "n_near_zero": 0,
                 "test_dose_levels": 2, "near_zero_threshold": 0.1, "fit_warnings": ""}
    return {"status": "ok", "artifact": "fixture_interpolation.joblib",
            "deployment_protocol": "interpolation", "training_min": 0, "training_max": 100,
            "benchmarks": {"interpolation": benchmark.copy(), "extrapolation": benchmark.copy()}}


def test_range_boundaries_are_inside_but_both_sides_flag(entry):
    entry["training_min"] = 10
    for dose in [10, 100]:
        assert not assess_prediction(entry, dose, 0.9)["out_of_range"]
    for dose in [9, 101]:
        assert assess_prediction(entry, dose, 0.9)["out_of_range"]


def test_changed_conditions_flag_even_when_dose_inside(entry):
    result = assess_prediction(entry, 50, 0.9, conditions_match=False)
    assert result["out_of_range"]
    assert "conditions" in " ".join(result["range_reasons"])


@pytest.mark.parametrize("protocol", ["interpolation", "extrapolation"])
def test_either_bad_or_missing_benchmark_makes_unreliable(entry, protocol):
    for share in [0.79, None, float("nan")]:
        changed = copy.deepcopy(entry)
        changed["benchmarks"][protocol]["share_within_10pct"] = share
        assert assess_prediction(changed, 50, 0.9)["unreliable"]


@pytest.mark.parametrize("noise", [0.79, None, float("nan")])
def test_low_or_missing_same_dose_evidence_makes_unreliable(entry, noise):
    assert assess_prediction(entry, 50, noise)["unreliable"]


def test_exact_reliability_threshold_is_allowed(entry):
    for benchmark in entry["benchmarks"].values():
        benchmark["share_within_10pct"] = 0.8
    assert not assess_prediction(entry, 50, 0.8)["unreliable"]


def test_near_zero_warning_uses_saved_training_threshold(entry):
    result = assess_prediction(entry, 50, 0.9, prediction=-0.05)
    assert result["near_zero_prediction"]
    assert result["near_zero_threshold"] == 0.1
    assert "absolute" in " ".join(result["cautions"])


def test_fitting_warnings_near_zero_points_and_tiny_tests_remain_visible(entry):
    entry["benchmarks"]["interpolation"].update(n_near_zero=2, test_dose_levels=1, fit_warnings="fixture warning")
    cautions = " ".join(assess_prediction(entry, 50, 0.9)["cautions"])
    assert "2 near-zero" in cautions
    assert "one held-out" in cautions
    assert "fixture warning" in cautions


def test_prediction_calls_saved_estimator_predict_without_fit(entry, monkeypatch, tmp_path):
    class FrozenEstimator:
        def fit(self, *args, **kwargs):
            raise AssertionError("Inference must never fit")

        def predict(self, x):
            return x[:, 0] * 2

    loaded = []
    def load(path):
        loaded.append(path)
        return FrozenEstimator()
    monkeypatch.setattr("src.predict.joblib.load", load)
    np.testing.assert_array_equal(predict_values(entry, [0, 50, 110], tmp_path), [0, 100, 220])
    assert loaded == [tmp_path / entry["artifact"]]


@pytest.mark.parametrize("filename", ["", "../elsewhere.joblib", "..\\elsewhere.joblib", "/elsewhere.joblib"])
def test_artifact_must_be_a_local_filename(entry, filename):
    entry["artifact"] = filename
    with pytest.raises(ValueError, match="local model"):
        artifact_path(entry)


def test_deployed_artifact_must_preserve_interpolation_holdout(entry):
    entry["deployment_protocol"] = "extrapolation"
    with pytest.raises(ValueError, match="interpolation"):
        artifact_path(entry)


@pytest.mark.parametrize("doses", [[], [-1], [float("inf")], [float("nan")]])
def test_invalid_exposure_values_are_rejected_before_loading(entry, doses):
    with pytest.raises(ValueError, match="finite, nonnegative"):
        predict_values(entry, doses)


GOOD_SKILL = {"leave_one_level_out": 0.4, "forward_chaining": 0.2}


def test_positive_skill_in_both_schemes_keeps_reliable(entry):
    assert not assess_prediction(entry, 50, 0.9, cv_skill=GOOD_SKILL)["unreliable"]


@pytest.mark.parametrize("scheme", ["leave_one_level_out", "forward_chaining"])
@pytest.mark.parametrize("skill", [0.0, -0.3, None, float("nan")])
def test_no_skill_over_baseline_or_missing_skill_makes_unreliable(entry, scheme, skill):
    skills = dict(GOOD_SKILL, **{scheme: skill})
    result = assess_prediction(entry, 50, 0.9, cv_skill=skills)
    assert result["unreliable"]
    assert any("baseline" in reason for reason in result["reliability_reasons"])


def test_skill_rule_never_removes_other_warnings(entry):
    entry["benchmarks"]["interpolation"]["share_within_10pct"] = 0.2
    assert assess_prediction(entry, 50, 0.9, cv_skill=GOOD_SKILL)["unreliable"]
