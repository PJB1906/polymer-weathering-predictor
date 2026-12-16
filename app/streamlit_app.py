"""Streamlit screening estimates from immutable held-out benchmark models."""
from __future__ import annotations

from pathlib import Path
from contextlib import closing
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st


MATERIALS = ("PET film", "PMMA acrylic", "PET backsheet")
MODEL_LABELS = {
    "linear": "Linear regression (baseline)", "power_law": "Power-law kinetic curve",
    "random_forest": "Random forest", "gradient_boosting": "Gradient boosting",
    "gaussian_process": "Gaussian process",
    "first_order": "First-order kinetic curve (monotone)",
    "isotonic": "Isotonic regression (monotone)",
}


def _match(frame: pd.DataFrame, group: dict) -> pd.DataFrame:
    import pandas as pd
    from src.models import GROUP_COLUMNS

    mask = pd.Series(True, index=frame.index)
    for column in GROUP_COLUMNS:
        mask &= frame[column].fillna("").astype(str).eq(str(group.get(column, "") or ""))
    return frame.loc[mask].copy()


def _benchmark_table(entry: dict) -> pd.DataFrame:
    import pandas as pd

    rows = []
    for protocol in ("interpolation", "extrapolation"):
        b = entry["benchmarks"].get(protocol, {})
        share = b.get("share_within_10pct")
        rows.append({
            "Protocol": protocol, "Status": b.get("status", "unavailable"),
            "Within +/-10%": f"{share:.1%}" if share is not None else "unavailable",
            "MAE": b.get("mae"), "RMSE": b.get("rmse"),
            "Test points": b.get("n_test"), "Relative-error points": b.get("n_relative"),
            "Near-zero points": b.get("n_near_zero"),
            "Training minimum": b.get("train_min"), "Training maximum": b.get("train_max"),
            "Training levels": b.get("train_dose_levels"), "Held-out levels": b.get("test_dose_levels"),
            "Held-out minimum": b.get("test_min"), "Held-out maximum": b.get("test_max"),
        })
    return pd.DataFrame(rows)


def main():
    st.set_page_config(page_title="Polymer weathering predictor", layout="wide")
    st.title("Polymer weathering predictor")
    st.caption("Screening estimates from public weathering measurements and whole-exposure-level tests.")
    st.warning("This is a screening estimate, not a replacement for physical testing.")
    paths = {
        "catalog": ROOT / "reports/models/catalog.json",
        "eligibility": ROOT / "reports/eligibility.csv",
        "assignments": ROOT / "reports/split_assignments.csv",
        "database": ROOT / "data/processed/weathering.db",
    }
    missing = [str(path.relative_to(ROOT)) for path in paths.values() if not path.is_file()]
    if missing:
        st.error("Prediction artifacts are unavailable. Rebuild them with `python -m src.pipeline` from the project directory.")
        st.caption("Missing: " + ", ".join(missing))
        return
    # Missing artifacts are reported before loading scientific/model libraries.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    from src.models import DEFAULT_MODEL, MODEL_NAMES
    from src.predict import (
        MIN_SKILL, RELIABILITY_THRESHOLD, assess_prediction, load_catalog, load_cv_skill, predict_values,
    )

    try:
        catalog = load_catalog(paths["catalog"])
        eligibility = pd.read_csv(paths["eligibility"], keep_default_na=False)
        assignments = pd.read_csv(paths["assignments"], keep_default_na=False)
        with closing(sqlite3.connect(paths["database"])) as connection:
            measurements = pd.read_sql_query("SELECT * FROM measurements", connection)
        all_skills = load_cv_skill(ROOT / "reports/cv_metrics.csv")
        cv_path = ROOT / "reports/cv_metrics.csv"
        cv_metrics = pd.read_csv(cv_path) if cv_path.is_file() else pd.DataFrame()
    except (OSError, ValueError, sqlite3.Error) as exc:
        st.error(f"Could not read prediction artifacts: {exc}")
        st.info("Run `python -m src.pipeline` to reproduce the database and models.")
        return

    material = st.selectbox("Material", MATERIALS, index=2)
    material_rows = eligibility[eligibility["material"].eq(material)]
    properties = sorted(material_rows["property"].unique().tolist())
    if not properties:
        st.info("No usable public measurements are recorded for this material.")
        return
    property_name = st.selectbox("Property", properties, index=properties.index("YI") if "YI" in properties else 0)
    property_rows = material_rows[material_rows["property"].eq(property_name)]
    exposures = property_rows["exposure_type"].unique().tolist()
    exposure = st.selectbox("Exposure type", exposures, format_func=lambda value: value or "Unreported")
    matching = property_rows[property_rows["exposure_type"].eq(exposure)]
    valid_mask = matching["eligible"].astype(str).str.lower().isin(["true", "1"])
    if not valid_mask.any():
        st.error("Prediction unavailable: the public data do not meet the documented modeling criteria.")
        for reason in matching["reason"].unique():
            st.write(reason)
        st.caption("Measurements remain in the database. Unknown units and conditions are left empty; they are never guessed.")
        st.dataframe(matching[["source_id", "rows", "dose_levels", "dose_unit", "reason"]], hide_index=True)
        return

    candidate_entries = [entry for entry in catalog["models"]
                         if entry["group"]["material"] == material
                         and entry["group"]["property"] == property_name
                         and entry["group"]["exposure_type"] == exposure]
    # Source and conditions remain distinct if later data add multiple cohorts.
    cohort_ids = list(dict.fromkeys(entry["group_id"] for entry in candidate_entries))
    if not cohort_ids:
        st.error("No saved model matches this eligible cohort. Run `python -m src.pipeline`.")
        return
    if len(cohort_ids) > 1:
        cohort = st.selectbox("Published source cohort", cohort_ids,
                              format_func=lambda gid: next(e["group"]["source_id"] + " | " + e["group"]["exposure_conditions"]
                                                           for e in candidate_entries if e["group_id"] == gid))
    else:
        cohort = cohort_ids[0]
    model_name = st.selectbox("Model", MODEL_NAMES, index=MODEL_NAMES.index(DEFAULT_MODEL),
                              format_func=lambda name: MODEL_LABELS[name])
    entry = next((e for e in candidate_entries if e["group_id"] == cohort and e["model"] == model_name), None)
    if entry is None:
        st.error("This saved model is unavailable. Run `python -m src.pipeline`.")
        return
    group = entry["group"]
    st.write("Published exposure conditions: " + (group["exposure_conditions"] or "unreported"))
    matches = st.checkbox("My exposure conditions match these", value=True)
    unit = group["dose_unit"] or "unit unreported"
    st.caption(f"Exposure coordinate: {unit}. Hours are elapsed exposure time used as a stress proxy, not radiation energy dose.")
    dose = st.number_input(f"Dose / exposure time ({unit})", min_value=0.0,
                           value=float(entry["training_min"]), step=100.0)
    property_unit = group["unit"] or "unreported; no unit is inferred"
    st.caption(f"Response unit: {property_unit}. Source: {group['source_id']}.")
    cohort_eligibility = _match(eligibility, group)
    raw_noise = cohort_eligibility.iloc[0]["noise_floor"] if len(cohort_eligibility) else ""
    noise_floor = float(raw_noise) if raw_noise != "" else None
    st.subheader("Held-out performance")
    st.dataframe(_benchmark_table(entry), hide_index=True, width="stretch")
    st.caption("Linear regression is the default declared before evaluation. Models are never ranked or selected using these held-out tests.")
    st.caption("The displayed prediction uses the unchanged interpolation-trained model; its held-out measurements remain excluded from fitting.")
    noise_text = f"{noise_floor:.1%}" if noise_floor is not None else "unavailable"
    st.write(f"Same-dose replicate-proxy share within +/-10% of the group median: **{noise_text}**.")
    st.caption(f"Reliability threshold: {RELIABILITY_THRESHOLD:.0%} for each held-out protocol and the same-dose share. Missing evidence also triggers unreliable. Specimen identities are unreported, so same-dose spread is only a replicate proxy.")
    cv_skill = all_skills.get((cohort, model_name), {})
    st.subheader("Cross-validation across all exposure levels")
    if len(cv_metrics):
        rows = cv_metrics[(cv_metrics["group_id"] == cohort) & (cv_metrics["model"].isin([model_name, "constant_baseline"]))]
        st.dataframe(pd.DataFrame({
            "Scheme": rows["scheme"].str.replace("_", " "), "Model": rows["model"],
            "Folds": rows["n_folds"], "Test points": rows["n_test"],
            "Within +/-10%": rows["share_within_10pct"].map(lambda x: "unavailable" if pd.isna(x) else f"{x:.1%}"),
            "MAE": rows["mae"], "Skill vs baseline": rows["mae_skill_vs_baseline"].round(2),
        }), hide_index=True, width="stretch")
    else:
        st.info("Cross-validation results are unavailable. Run `python -m src.pipeline`.")
    st.caption(f"The model must also beat a constant, dose-blind baseline (skill > {MIN_SKILL:g}) in both schemes; otherwise its ±10% hits do not show dose dependence and it is marked unreliable.")
    try:
        measured = _match(measurements, group)
        grid = np.linspace(0, max(float(measured["dose"].max()), float(dose), float(entry["training_max"])), 250)
        combined = np.concatenate(([dose], grid))
        predicted = predict_values(entry, combined, ROOT / "reports/models")
        value = float(predicted[0])
    except (OSError, ValueError, RuntimeError) as exc:
        assessment = assess_prediction(entry, dose, noise_floor, matches, cv_skill=cv_skill)
        if assessment["out_of_range"]:
            st.error("OUT OF RANGE — " + " ".join(assessment["range_reasons"]))
        if assessment["unreliable"]:
            st.warning("UNRELIABLE — " + " ".join(assessment["reliability_reasons"]))
        st.error(f"Prediction unavailable: {exc}")
        st.info("Run `python -m src.pipeline` to rebuild the saved artifacts.")
        return
    assessment = assess_prediction(entry, dose, noise_floor, matches, value, cv_skill=cv_skill)
    st.metric("Predicted property value", f"{value:.6g}")
    st.write("Model used: " + MODEL_LABELS[model_name])
    if assessment["out_of_range"]:
        st.error("OUT OF RANGE — " + " ".join(assessment["range_reasons"]))
    if assessment["unreliable"]:
        st.warning("UNRELIABLE — " + " ".join(assessment["reliability_reasons"]))
    if assessment["near_zero_prediction"]:
        st.warning("NEAR ZERO — Relative percentage error is unstable; assess absolute error and confirm with physical testing.")
    for caution in assessment["cautions"]:
        st.info(caution)
    membership = assignments[(assignments["group_id"] == cohort) & assignments["protocol"].eq("interpolation")]
    plot_data = measured.merge(membership[["record_id", "role"]], on="record_id", how="left", validate="one_to_one")
    fig, axis = plt.subplots(figsize=(9, 4.5), layout="constrained")
    for role, label, color, marker in (("train", "Measured: interpolation training", "#1b667a", "o"),
                                       ("test", "Measured: interpolation held out", "#c26a21", "x")):
        points = plot_data[plot_data["role"].eq(role)]
        axis.scatter(points["dose"], points["value"], label=label, color=color, marker=marker, alpha=0.7)
    axis.plot(grid, predicted[1:], label="Model predictions (not measurements)", color="#673c91")
    axis.scatter([dose], [value], marker="*", s=170, color="#ad2146", label="Requested prediction", zorder=5)
    axis.axvline(entry["training_max"], color="#777777", linestyle=":", label="Deployed training maximum")
    axis.set(xlabel=f"Exposure time / dose ({unit})", ylabel=f"{property_name} ({group['unit'] or 'unit unreported'})")
    axis.grid(alpha=0.2)
    axis.legend(fontsize=8)
    st.pyplot(fig)
    plt.close(fig)
    st.caption("Measured points retain their original values. The curve is the saved model's predictions. Extrapolation and changed conditions require physical validation.")


if __name__ == "__main__":
    main()
