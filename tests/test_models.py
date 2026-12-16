"""Small invented fixtures check split invariants and metric behavior only."""
import numpy as np
import pandas as pd
import pytest
import joblib

from src.evaluate import dose_split, error_metrics, near_zero_threshold, run_evaluation
from src.models import GROUP_COLUMNS, MODEL_NAMES, PowerLawRegressor, make_model


@pytest.mark.parametrize("protocol", ["interpolation", "extrapolation"])
@pytest.mark.parametrize("levels", [4, 5, 7, 20])
def test_dose_level_separation(protocol, levels):
    doses = np.repeat(np.arange(levels, dtype=float), 3)
    train, test = dose_split(doses, protocol)
    assert set(train).isdisjoint(test)
    assert set(train) | set(test) == set(range(len(doses)))
    assert set(doses[train]).isdisjoint(doses[test])
    assert len(np.unique(doses[train])) >= 3
    if protocol == "interpolation":
        assert doses[train].min() < doses[test].min() <= doses[test].max() < doses[train].max()
    else:
        assert doses[train].max() < doses[test].min()


def test_insufficient_levels_and_invalid_doses():
    with pytest.raises(ValueError, match="four"):
        dose_split([0, 1, 2], "interpolation")
    with pytest.raises(ValueError, match="finite"):
        dose_split([0, 1, 2, np.inf], "extrapolation")


def test_scaler_is_training_only():
    model = make_model("linear")
    x_train = np.array([[0.0], [1.0], [2.0]])
    model.fit(x_train, [1, 2, 3])
    mean_before = model.named_steps["standardscaler"].mean_.copy()
    model.predict([[10000]])
    np.testing.assert_array_equal(mean_before, [1.0])
    np.testing.assert_array_equal(model.named_steps["standardscaler"].mean_, mean_before)


def test_powerlaw_scaling_and_negative_slope():
    x = np.array([0.0, 10.0, 20.0, 30.0]).reshape(-1, 1)
    model = PowerLawRegressor().fit(x, [10, 9, 8, 7])
    assert model.x_scale_ == 30
    np.testing.assert_allclose(model.predict([[15]]), [8.5], atol=1e-5)
    assert model.k_ < 0
    with pytest.raises(ValueError):
        model.predict([[-1]])
    with pytest.raises(ValueError, match="three"):
        model.fit([[0], [1]], [0, 1])


def test_relative_metric_excludes_near_zero_but_absolute_keeps_it():
    threshold = near_zero_threshold([10, 10, 10])
    result = error_metrics([0, 10, -10], [1, 10.5, -12], threshold)
    assert result["n_test"] == 3
    assert result["n_relative"] == 2 and result["n_near_zero"] == 1
    assert result["share_within_10pct"] == 0.5
    assert result["mae"] == pytest.approx(3.5 / 3)
    assert error_metrics([0], [2], threshold)["share_within_10pct"] is None


def test_benchmarks_log_failure_and_preserve_deployment_holdout(tmp_path, monkeypatch):
    import src.evaluate as evaluate

    rows = []
    metadata = dict(zip(GROUP_COLUMNS, ["test-only", "test-polymer", "test-property", "test-exposure", "test-conditions", "h", "test-unit"]))
    for i, dose in enumerate(np.repeat([0, 1, 2, 3], 3)):
        rows.append({**metadata, "record_id": f"test-{i}", "dose": dose, "value": float(dose + 1)})
    data = pd.DataFrame(rows)
    eligibility = pd.DataFrame([{**metadata, "eligible": True}])
    real_make_model = evaluate.make_model

    def fail_power(name):
        if name == "power_law":
            raise RuntimeError("test deliberate fit failure")
        return real_make_model(name)

    monkeypatch.setattr(evaluate, "make_model", fail_power)
    catalog = run_evaluation(data, eligibility, tmp_path)
    metrics = pd.read_csv(tmp_path / "metrics.csv")
    assert len(metrics) == 2 * len(MODEL_NAMES)
    failed = metrics.loc[metrics.model == "power_law"]
    assert (failed.status == "failed").all()
    assert failed.error.str.contains("test deliberate").all()
    assignments = pd.read_csv(tmp_path / "split_assignments.csv")
    for _, split in assignments.groupby("protocol"):
        assert split.groupby("dose").role.nunique().max() == 1
    linear = next(entry for entry in catalog["models"] if entry["model"] == "linear")
    assert linear["n_training"] == 9
    assert linear["benchmarks"]["extrapolation"]["train_max"] == 2
    assert linear["training_max"] == 3
    assert "interpolation" in linear["artifact"]
    assert not list((tmp_path / "models").glob("*full*"))
    saved = joblib.load(tmp_path / "models" / linear["artifact"])
    actual_train = assignments.loc[
        (assignments.protocol == "interpolation") & (assignments.role == "train"), "dose"
    ]
    assert saved.named_steps["standardscaler"].mean_[0] == pytest.approx(actual_train.mean())
    assert saved.named_steps["standardscaler"].mean_[0] != pytest.approx(data.dose.mean())
    assert catalog["default_model"] == "linear"


def test_no_eligible_groups_rejected(tmp_path):
    metadata = dict(zip(GROUP_COLUMNS, ["test"] * len(GROUP_COLUMNS)))
    with pytest.raises(ValueError, match="no groups"):
        run_evaluation(pd.DataFrame([{**metadata, "dose": 0, "value": 1}]), pd.DataFrame([{**metadata, "eligible": False}]), tmp_path)


def test_first_order_recovers_invented_curve_and_is_monotone():
    from src.models import FirstOrderRegressor
    x = np.repeat([0.0, 200.0, 400.0, 800.0, 1200.0], 2).reshape(-1, 1)
    y = 10.0 - 6.0 * np.exp(-0.003 * x.reshape(-1))  # rising to a plateau of 10
    model = FirstOrderRegressor().fit(x, y)
    assert model.y_inf_ == pytest.approx(10.0, rel=1e-4)
    assert model.y0_ == pytest.approx(4.0, rel=1e-4)
    assert model.rate_ == pytest.approx(0.003, rel=1e-3)
    grid = np.linspace(0, 5000, 200).reshape(-1, 1)
    assert np.all(np.diff(model.predict(grid)) >= -1e-12)
    with pytest.raises(ValueError, match="nonnegative"):
        model.predict([[-1.0]])


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_isotonic_direction_from_training_and_flat_outside_range(sign):
    from src.models import MonotoneIsotonicRegressor
    x = np.array([0, 0, 1, 1, 2, 2, 3, 3], dtype=float).reshape(-1, 1)
    y = sign * np.array([1.0, 1.2, 2.0, 1.9, 2.5, 2.4, 4.0, 4.1])
    model = MonotoneIsotonicRegressor().fit(x, y)
    assert model.increasing_ is (sign > 0)
    prediction = model.predict(np.linspace(0, 3, 50).reshape(-1, 1))
    steps = np.diff(prediction) * sign
    assert np.all(steps >= -1e-12)
    # Clipped: no trend extrapolation beyond the highest training dose.
    assert model.predict([[100.0]])[0] == pytest.approx(model.predict([[3.0]])[0])


@pytest.mark.parametrize("name", ["first_order", "isotonic"])
def test_monotone_models_reject_too_few_levels(name):
    with pytest.raises(ValueError, match="three distinct"):
        make_model(name).fit([[0.0], [0.0], [1.0]], [1.0, 1.0, 2.0])


def test_absolute_tolerances_from_training_only():
    from src.evaluate import absolute_tolerances
    x = [0, 0, 0, 100, 100, 200]
    y = [1.0, 2.0, 3.0, 5.0, 7.0, 11.0]
    tol = absolute_tolerances(x, y)
    assert tol["range_tolerance"] == pytest.approx(0.10 * (11.0 - 1.0))
    # Pooled within-level SD: level 0 SS=2 (dof 2), level 100 SS=2 (dof 1) -> sqrt(4/3).
    assert tol["noise_tolerance"] == pytest.approx(2.0 * np.sqrt(4.0 / 3.0))


def test_absolute_tolerances_unavailable_cases():
    from src.evaluate import absolute_tolerances
    assert absolute_tolerances([0, 1, 2], [1.0, 2.0, 3.0])["noise_tolerance"] is None  # no replicates
    assert absolute_tolerances([0, 0, 1], [2.0, 2.0, 2.0])["range_tolerance"] is None  # no change


def test_secondary_metrics_handle_near_zero_values():
    tolerances = {"range_tolerance": 0.5, "noise_tolerance": None}
    result = error_metrics([0.0, 0.01, 3.0], [0.2, -0.6, 3.2], threshold=0.1, tolerances=tolerances)
    # Relative share skips the two near-zero readings; the range tolerance judges all three.
    assert result["n_relative"] == 1 and result["share_within_10pct"] == 1.0
    assert result["share_within_range_tol"] == pytest.approx(2 / 3)
    assert result["share_within_noise_tol"] is None
