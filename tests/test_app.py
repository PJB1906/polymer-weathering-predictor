"""Run actual Streamlit interactions locally; no network or training is used."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app/streamlit_app.py"
CATALOG = ROOT / "reports/models/catalog.json"


@pytest.fixture
def app():
    if not CATALOG.is_file():
        pytest.skip("Run python -m src.pipeline to generate the real benchmark artifacts first.")
    application = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not application.exception
    return application


def _select(application, label):
    return next(widget for widget in application.selectbox if widget.label == label)


def test_missing_artifacts_offer_rebuild_command(monkeypatch):
    original = Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda path: False if path == CATALOG else original(path))
    application = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not application.exception
    assert any("python -m src.pipeline" in error.value for error in application.error)


def test_default_uses_linear_and_shows_both_protocols_and_unreliable(app):
    assert _select(app, "Material").value == "PET backsheet"
    assert _select(app, "Model").value == "linear"
    assert app.metric
    table = app.dataframe[0].value
    assert set(table["Protocol"]) == {"interpolation", "extrapolation"}
    assert {"MAE", "RMSE", "Test points", "Relative-error points", "Near-zero points"} <= set(table.columns)
    assert any("UNRELIABLE" in warning.value for warning in app.warning)
    assert any("not a replacement for physical testing" in warning.value for warning in app.warning)


def test_nonmatching_conditions_and_high_dose_flag_out_of_range(app):
    app.checkbox[0].uncheck().run()
    assert not app.exception
    assert any("OUT OF RANGE" in error.value and "conditions" in error.value for error in app.error)
    app.checkbox[0].check()
    app.number_input[0].set_value(2000.0).run()
    assert not app.exception
    assert any("OUT OF RANGE" in error.value and "training range" in error.value for error in app.error)


def test_unavailable_material_explains_exclusion(app):
    _select(app, "Material").select("PMMA acrylic").run()
    assert not app.exception
    assert any("Prediction unavailable" in error.value for error in app.error)
    assert any("dose unit unreported" in element.value for element in app.markdown)
    assert not app.metric


def test_pet_film_predicts_in_hours(app):
    _select(app, "Material").select("PET film").run()
    assert not app.exception
    assert not any("Prediction unavailable" in error.value for error in app.error)
    assert app.metric
    assert len(app.dataframe[0].value) == 2


def test_all_models_can_be_selected_without_refitting(app):
    from unittest.mock import patch
    from sklearn.pipeline import Pipeline
    with patch.object(Pipeline, "fit", side_effect=AssertionError("App must not fit")):
        for name in ["power_law", "random_forest", "gradient_boosting", "gaussian_process",
                     "first_order", "isotonic"]:
            _select(app, "Model").select(name).run()
            assert not app.exception
            assert app.metric or any("Prediction unavailable" in error.value for error in app.error)


def test_model_no_better_than_constant_baseline_is_unreliable(app):
    # Real artifacts: PET film ChainScission barely changes, so a constant guess is as good.
    _select(app, "Material").select("PET film").run()
    _select(app, "Property").select("ChainScission").run()
    assert not app.exception
    assert any("UNRELIABLE" in w.value and "dose-blind baseline" in w.value for w in app.warning)


def _choose(app, material, prop, model):
    _select(app, "Material").select(material).run()
    _select(app, "Property").select(prop).run()
    _select(app, "Model").select(model).run()
    assert not app.exception


def test_time_to_threshold_shows_interval_and_band(app):
    _choose(app, "PET film", "UVStabBleaching", "first_order")
    assert any("Estimated exposure until" in metric.label for metric in app.metric)
    assert any("90% prediction interval" in md.value for md in app.markdown)
    assert any("90% band from the conformal interval" in md.value for md in app.markdown)


def test_backsheet_has_no_interval_or_band(app):
    assert any("Prediction interval unavailable" in info.value and "4 training levels" in info.value for info in app.info)
    assert any("No uncertainty band" in info.value for info in app.info)


def test_threshold_beyond_training_range_needs_opt_in_and_is_flagged(app):
    from src.predict import load_catalog, predict_values
    _choose(app, "PET film", "YI", "linear")
    entry = next(e for e in load_catalog(CATALOG)["models"]
                 if e["group"]["material"] == "PET film" and e["group"]["property"] == "YI" and e["model"] == "linear")
    start, end = predict_values(entry, [entry["training_min"], entry["training_max"]])
    beyond = float(end + 0.2 * (end - start))  # linear trend reaches this only after the training maximum
    app.number_input[1].set_value(beyond).run()
    assert any("never reaches or exceeds" in info.value and "Tick the box" in info.value for info in app.info)
    app.checkbox[1].check().run()
    assert not app.exception
    assert any("OUT OF RANGE" in error.value and "extrapolation" in error.value for error in app.error)
