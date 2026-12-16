"""Invented fixtures check cross-validation separation and baseline behaviour only."""
import numpy as np
import pandas as pd
import pytest

from src.crossval import CV_MODELS, level_folds, run_crossval
from src.models import BASELINE_MODEL, GROUP_COLUMNS, make_model


@pytest.mark.parametrize("n_levels", [4, 5, 8, 12])
def test_leave_one_level_out_tests_each_interior_level_once(n_levels):
    doses = np.repeat(np.arange(n_levels, dtype=float) * 168.0, 3)
    folds = list(level_folds(doses, "leave_one_level_out"))
    levels = np.unique(doses)
    assert [level for level, _, _ in folds] == list(levels[1:-1])
    for level, train, test in folds:
        assert set(train).isdisjoint(test)
        assert set(train) | set(test) == set(range(len(doses)))
        assert set(doses[test]) == {level}
        assert level not in set(doses[train])
        assert doses[train].min() < level < doses[train].max()


@pytest.mark.parametrize("n_levels", [4, 5, 8, 12])
def test_forward_chaining_never_trains_on_later_levels(n_levels):
    doses = np.repeat(np.arange(n_levels, dtype=float), [1 + i % 3 for i in range(n_levels)])
    folds = list(level_folds(doses, "forward_chaining"))
    assert len(folds) == n_levels - 3
    for level, train, test in folds:
        assert set(doses[test]) == {level}
        assert doses[train].max() < level
        assert len(np.unique(doses[train])) >= 3
        # Every lower level trains; nothing at or above the test level does.
        assert set(doses[train]) == {d for d in doses if d < level}


def test_folds_reject_too_few_levels_and_unknown_scheme():
    with pytest.raises(ValueError, match="four"):
        list(level_folds([0, 1, 2, 2], "leave_one_level_out"))
    with pytest.raises(ValueError, match="unknown"):
        list(level_folds([0, 1, 2, 3], "random"))


def test_baseline_predicts_training_mean_only():
    model = make_model(BASELINE_MODEL).fit([[0.0], [1.0], [2.0]], [1.0, 2.0, 6.0])
    np.testing.assert_allclose(model.predict([[0.0], [500.0]]), [3.0, 3.0])


def _fixture(values_by_level):
    rows = []
    for dose, values in values_by_level.items():
        for j, value in enumerate(values):
            rows.append({"source_id": "fixture", "material": "Invented", "property": "P",
                         "exposure_type": "UV", "exposure_conditions": "", "dose_unit": "h",
                         "unit": "", "dose": dose, "value": value,
                         "record_id": f"fixture:{dose}:{j}"})
    data = pd.DataFrame(rows)
    eligibility = data[GROUP_COLUMNS].drop_duplicates().assign(eligible=True)
    return data, eligibility


def test_crossval_outputs_skill_and_logs_failures(tmp_path, monkeypatch):
    # Perfectly linear invented data: linear should beat the constant baseline.
    data, eligibility = _fixture({float(d): [1.0 + 0.01 * d, 1.0 + 0.01 * d] for d in range(0, 700, 100)})
    import src.crossval as crossval
    real = crossval._fit_predict

    def flaky(name, x_train, y_train, x_test):
        if name == "random_forest" and x_test[0, 0] == 300.0:
            raise RuntimeError("invented failure")
        return real(name, x_train, y_train, x_test)

    monkeypatch.setattr(crossval, "_fit_predict", flaky)
    summary = run_crossval(data, eligibility, tmp_path)
    assert set(summary["model"]) == set(CV_MODELS)
    folds = pd.read_csv(tmp_path / "cv_folds.csv")
    predictions = pd.read_csv(tmp_path / "cv_predictions.csv")
    failed = folds[folds["status"] == "failed"]
    assert len(failed) == 2  # one level, failing in both schemes
    assert set(failed["model"]) == {"random_forest"}
    assert (failed["test_level"] == 300.0).all()
    rf = summary[(summary["model"] == "random_forest") & (summary["scheme"] == "leave_one_level_out")].iloc[0]
    assert rf["n_failed_folds"] == 1 and rf["n_folds"] == 5
    assert rf["n_test"] == 8  # 4 surviving interior levels x 2 readings
    linear = summary[(summary["model"] == "linear")]
    assert (linear["mae"] < 1e-9).all()
    assert (linear["mae_skill_vs_baseline"] > 0.99).all()
    baseline = summary[summary["model"] == BASELINE_MODEL]
    assert (baseline["mae_skill_vs_baseline"].abs() < 1e-12).all()
    # Each reading is tested at most once per scheme and model.
    assert not predictions.duplicated(["scheme", "model", "record_id"]).any()
