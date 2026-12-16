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


def _dose_range(low, high, levels) -> str:
    if low is None or high is None:
        return "unavailable"
    span = f"{low:g}" if low == high else f"{low:g}–{high:g}"
    return f"{span} ({levels} level{'s' if levels != 1 else ''})"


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
            "Training doses": _dose_range(b.get("train_min"), b.get("train_max"), b.get("train_dose_levels")),
            "Held-out doses": _dose_range(b.get("test_min"), b.get("test_max"), b.get("test_dose_levels")),
        })
    return pd.DataFrame(rows)


STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&display=swap');
:root { --ink:#18222E; --uv:#4B3BA8; --amber:#C98A16; --rust:#B4442C; --rule:#D5DAE0; --muted:#5A6675; }
html, body, .stApp { font-family:'Archivo', sans-serif; }
.block-container { padding-top:2.2rem; max-width:1320px; }
h1, h2, h3 { font-family:'Archivo', sans-serif; font-stretch:72%; letter-spacing:-0.01em; color:var(--ink); }
.pw-head h1 { font-size:2.6rem; font-weight:800; line-height:1.02; margin:0; padding:0; }
.pw-head p { color:var(--muted); max-width:62ch; margin:.4rem 0 0; font-size:1rem; }
.pw-strip { height:14px; border-radius:3px; margin:.6rem 0 .25rem; position:relative;
  background:linear-gradient(90deg, #EEF1F4 0%, #F1E9C6 45%, #D9A63A 80%, #9A5B12 100%);
  box-shadow:inset 0 0 0 1px rgba(24,34,46,.12); }
.pw-strip .pw-mark { position:absolute; top:-5px; width:3px; height:24px; background:var(--ink); border-radius:1px; }
.pw-strip .pw-limit { position:absolute; top:0; bottom:0; right:0; background:repeating-linear-gradient(135deg,
  rgba(24,34,46,.14) 0 4px, transparent 4px 8px); }
.pw-scale { display:flex; justify-content:space-between; font-size:.8rem; color:var(--muted); }
.pw-value { font-size:3.4rem; font-weight:800; font-stretch:70%; line-height:1; color:var(--ink); margin:.2rem 0 .1rem; }
.pw-sub { color:var(--muted); font-size:.92rem; }
.pw-flags { display:flex; flex-wrap:wrap; gap:.4rem; margin:.7rem 0 .2rem; }
.pw-flag { font-size:.82rem; font-weight:600; padding:.18rem .6rem; border-radius:999px; border:1px solid; }
.pw-ok { color:#2E6B4F; border-color:#9CC7B0; background:#EAF4EE; }
.pw-bad { color:var(--rust); border-color:#E3B2A6; background:#FBEDE9; }
[data-testid="stMetricValue"] { font-stretch:70%; font-weight:800; font-size:3.2rem; line-height:1.05; }
[data-testid="stVerticalBlockBorderWrapper"] { background:#FFFFFF; }
[data-baseweb="select"] input { outline:none !important; box-shadow:none !important; }
</style>
"""


def _verdict_html(value, unit, model_label, assessment, dose, lower, upper, dose_unit) -> str:
    """Prediction readout plus a specimen strip that ages from clear to amber across the dose axis."""
    from html import escape

    span_end = max(upper * 1.25, dose * 1.05, 1e-9)
    mark = min(max(dose / span_end, 0.0), 1.0) * 100
    limit = (1 - upper / span_end) * 100
    flags = [("Out of range", False) if assessment["out_of_range"] else ("Within training range", True),
             ("Unreliable", False) if assessment["unreliable"] else ("Passes reliability checks", True)]
    if assessment["near_zero_prediction"]:
        flags.append(("Near zero", False))
    chips = "".join(f'<span class="pw-flag {"pw-ok" if ok else "pw-bad"}">{escape(t)}</span>' for t, ok in flags)
    return (f'<div class="pw-sub">{escape(unit)} at {dose:,.0f} {escape(dose_unit)}, from {escape(model_label.lower())}</div>'
            f'<div class="pw-flags">{chips}</div>'
            f'<div class="pw-strip" role="img" aria-label="Requested dose on the exposure axis; hatched area lies beyond training data">'
            f'<div class="pw-limit" style="width:{limit:.1f}%"></div><div class="pw-mark" style="left:calc({mark:.1f}% - 1px)"></div></div>'
            f'<div class="pw-scale"><span>0</span><span>Training max {upper:,.0f}</span><span>{span_end:,.0f} {escape(dose_unit)}</span></div>')


def main():
    st.set_page_config(page_title="Polymer weathering predictor", layout="wide")
    st.markdown(STYLE, unsafe_allow_html=True)
    st.markdown('<div class="pw-head"><h1>Polymer weathering predictor</h1>'
                '<p>Estimate how a property drifts with exposure, using public weathering data and models '
                'tested on doses they never saw.</p></div>', unsafe_allow_html=True)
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
        MIN_SKILL, RELIABILITY_THRESHOLD, assess_prediction, load_catalog, load_cv_skill,
        load_deployed_intervals, predict_values, time_to_threshold,
    )

    try:
        catalog = load_catalog(paths["catalog"])
        eligibility = pd.read_csv(paths["eligibility"], keep_default_na=False)
        assignments = pd.read_csv(paths["assignments"], keep_default_na=False)
        with closing(sqlite3.connect(paths["database"])) as connection:
            measurements = pd.read_sql_query("SELECT * FROM measurements", connection)
        all_skills = load_cv_skill(ROOT / "reports/cv_metrics.csv")
        deployed_intervals = load_deployed_intervals(ROOT / "reports/deployed_intervals.csv")
        coverage_path = ROOT / "reports/interval_metrics.csv"
        interval_metrics = pd.read_csv(coverage_path) if coverage_path.is_file() else pd.DataFrame()
        cv_path = ROOT / "reports/cv_metrics.csv"
        cv_metrics = pd.read_csv(cv_path) if cv_path.is_file() else pd.DataFrame()
    except (OSError, ValueError, sqlite3.Error) as exc:
        st.error(f"Could not read prediction artifacts: {exc}")
        st.info("Run `python -m src.pipeline` to reproduce the database and models.")
        return

    controls, results = st.columns([1, 2.3], gap="large")
    with controls:
        st.subheader("Specimen and exposure")
        cohort_info = _inputs(st, pd, eligibility, catalog, MODEL_NAMES, DEFAULT_MODEL)
    if cohort_info is None:
        return
    entry, cohort, model_name, matches, dose, unit = cohort_info
    with results:
        _results(st, plt, np, pd, entry, cohort, model_name, matches, dose, unit, eligibility, assignments,
                 measurements, all_skills, deployed_intervals, interval_metrics, cv_metrics,
                 MIN_SKILL, RELIABILITY_THRESHOLD, assess_prediction, predict_values, time_to_threshold)


def _inputs(st, pd, eligibility, catalog, MODEL_NAMES, DEFAULT_MODEL):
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
    return entry, cohort, model_name, matches, dose, unit


def _results(st, plt, np, pd, entry, cohort, model_name, matches, dose, unit, eligibility, assignments,
             measurements, all_skills, deployed_intervals, interval_metrics, cv_metrics,
             MIN_SKILL, RELIABILITY_THRESHOLD, assess_prediction, predict_values, time_to_threshold):
    group = entry["group"]
    property_name = group["property"]
    property_unit = group["unit"] or "unreported; no unit is inferred"
    st.caption(f"Response unit: {property_unit}. Source: {group['source_id']}.")
    cohort_eligibility = _match(eligibility, group)
    raw_noise = cohort_eligibility.iloc[0]["noise_floor"] if len(cohort_eligibility) else ""
    noise_floor = float(raw_noise) if raw_noise != "" else None
    cv_skill = all_skills.get((cohort, model_name), {})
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
    lower, upper = float(entry["training_min"]), float(entry["training_max"])
    with st.container(border=True):
        st.metric("Predicted property value", f"{value:.6g}")
        st.markdown(_verdict_html(value, group["unit"] or "unit unreported", MODEL_LABELS[model_name], assessment,
                                  dose, lower, upper, unit), unsafe_allow_html=True)
    curve_tab, threshold_tab, performance_tab = st.tabs(["Curve against measurements", "Time to threshold", "Held-out performance"])
    with performance_tab:
        st.subheader("Held-out performance")
        st.dataframe(_benchmark_table(entry), hide_index=True, width="stretch")
        st.caption("Linear regression is the default declared before evaluation. Models are never ranked or selected using these held-out tests.")
        st.caption("The displayed prediction uses the unchanged interpolation-trained model; its held-out measurements remain excluded from fitting.")
        noise_text = f"{noise_floor:.1%}" if noise_floor is not None else "unavailable"
        st.write(f"Same-dose replicate-proxy share within +/-10% of the group median: **{noise_text}**.")
        st.caption(f"Reliability threshold: {RELIABILITY_THRESHOLD:.0%} for each held-out protocol and the same-dose share. Missing evidence also triggers unreliable. Specimen identities are unreported, so same-dose spread is only a replicate proxy.")
        st.subheader("Cross-validation across all exposure levels")
        if len(cv_metrics):
            rows = cv_metrics[(cv_metrics["group_id"] == cohort) & (cv_metrics["model"].isin([model_name, "constant_baseline"]))]
            st.dataframe(pd.DataFrame({
                "Scheme": rows["scheme"].str.replace("_", " "), "Model": rows["model"],
                "Folds": rows["n_folds"], "Test points": rows["n_test"],
                "Within +/-10%": rows["share_within_10pct"].map(lambda x: "unavailable" if pd.isna(x) else f"{x:.1%}"),
                "Within 10% of range": rows["share_within_range_tol"].map(lambda x: "unavailable" if pd.isna(x) else f"{x:.1%}"),
                "Within replicate noise": rows["share_within_noise_tol"].map(lambda x: "unavailable" if pd.isna(x) else f"{x:.1%}"),
                "MAE": rows["mae"], "Skill vs baseline": rows["mae_skill_vs_baseline"].round(2),
            }), hide_index=True, width="stretch")
        else:
            st.info("Cross-validation results are unavailable. Run `python -m src.pipeline`.")
        st.caption(f"The model must also beat a constant, dose-blind baseline (skill > {MIN_SKILL:g}) in both schemes; otherwise its ±10% hits do not show dose dependence and it is marked unreliable.")
    if assessment["out_of_range"]:
        st.error("OUT OF RANGE — " + " ".join(assessment["range_reasons"]))
    if assessment["unreliable"]:
        st.warning("UNRELIABLE — " + " ".join(assessment["reliability_reasons"]))
    if assessment["near_zero_prediction"]:
        st.warning("NEAR ZERO — Relative percentage error is unstable; assess absolute error and confirm with physical testing.")
    for caution in assessment["cautions"]:
        st.info(caution)
    interval = deployed_intervals.get((cohort, model_name), {})
    halfwidth = interval.get("halfwidth")
    lower, upper = float(entry["training_min"]), float(entry["training_max"])
    if halfwidth is not None and lower <= dose <= upper:
        coverage = None
        if len(interval_metrics):
            match = interval_metrics[(interval_metrics["group_id"] == cohort) & (interval_metrics["model"] == model_name)
                                     & (interval_metrics["scheme"] == "leave_one_level_out")
                                     & (interval_metrics["method"] == "conformal") & (interval_metrics["n_test"] > 0)]
            coverage = float(match["coverage"].iloc[0]) if len(match) else None
        coverage_text = f"{coverage:.0%}" if coverage is not None else "not measurable"
        st.write(f"90% prediction interval: **{value - halfwidth:.6g} to {value + halfwidth:.6g}** "
                 f"(conformal, ±{halfwidth:.4g}). Measured coverage in leave-one-level-out tests: {coverage_text}.")
    elif halfwidth is not None:
        st.info("No prediction interval outside the training range: the interval is calibrated for interpolation only.")
    else:
        st.info("Prediction interval unavailable: " + (interval.get("status") or "not generated; run `python -m src.pipeline`") + ".")
    with threshold_tab:
        crossing = _time_to_threshold_panel(st, np, entry, unit, property_name, halfwidth, assessment,
                                            predict_values, time_to_threshold)
    if crossing["central"] is not None and crossing["central"] > grid[-1]:
        # Show an opted-in extrapolated crossing on the curve as well.
        grid = np.linspace(0, 1.05 * crossing["central"], 250)
        predicted = np.concatenate(([value], predict_values(entry, grid, ROOT / "reports/models")))
    with curve_tab:
        st.subheader("Measured data and model")
        membership = assignments[(assignments["group_id"] == cohort) & assignments["protocol"].eq("interpolation")]
        plot_data = measured.merge(membership[["record_id", "role"]], on="record_id", how="left", validate="one_to_one")
        fig, axis = plt.subplots(figsize=(9, 4.5), layout="constrained")
        for role, label, color, marker in (("train", "Measured: interpolation training", "#4B3BA8", "o"),
                                           ("test", "Measured: interpolation held out", "#C98A16", "D")):
            points = plot_data[plot_data["role"].eq(role)]
            axis.scatter(points["dose"], points["value"], label=label, color=color, marker=marker, alpha=0.7)
        axis.plot(grid, predicted[1:], label="Model predictions (not measurements)", color="#18222E", linewidth=1.8)
        if halfwidth is not None:
            inside = (grid >= lower) & (grid <= upper)
            axis.fill_between(grid[inside], predicted[1:][inside] - halfwidth, predicted[1:][inside] + halfwidth,
                              color="#4B3BA8", alpha=0.12, label="90% conformal interval (training range only)")
        axis.scatter([dose], [value], marker="*", s=170, color="#B4442C", label="Requested prediction", zorder=5)
        axis.axvline(entry["training_max"], color="#5A6675", linestyle=":", label="Deployed training maximum")
        axis.axhline(crossing["target"], color="#b8860b", linestyle="--", linewidth=1.2, label="Threshold")
        if crossing["central"] is not None:
            if crossing["band_available"] and not crossing["extrapolated"]:
                band_end = crossing["latest"] if crossing["latest"] is not None else upper
                axis.axvspan(crossing["earliest"], band_end, color="#b8860b", alpha=0.12,
                             label="Time-to-threshold 90% band")
            axis.axvline(crossing["central"], color="#b8860b", linewidth=1.2, label="Estimated time to threshold")
        axis.set(xlabel=f"Exposure time / dose ({unit})", ylabel=f"{property_name} ({group['unit'] or 'unit unreported'})")
        axis.grid(alpha=0.25, linewidth=0.6)
        for side in ("top", "right"):
            axis.spines[side].set_visible(False)
        fig.patch.set_facecolor("#FFFFFF")
        axis.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0)
        st.pyplot(fig)
        plt.close(fig)
        st.caption("Measured points retain their original values. The curve is the saved model's predictions. Extrapolation and changed conditions require physical validation.")


def _fmt_dose(value, unit):
    return f"{value:,.0f} {unit}"


def _time_to_threshold_panel(st, np, entry, unit, property_name, halfwidth, assessment, predict_values, time_to_threshold):
    """Exposure at which the deployed model's prediction first reaches a user-set limit."""
    st.subheader("Time to threshold")
    lower, upper = float(entry["training_min"]), float(entry["training_max"])
    start, end = predict_values(entry, [lower, upper], ROOT / "reports/models")
    rising_default = bool(end >= start)
    direction = st.radio("The property", ["rises to or above", "falls to or below"],
                         index=0 if rising_default else 1, horizontal=True)
    rising = direction == "rises to or above"
    basis = st.radio("Threshold given as", ["absolute value", "change from predicted start"], horizontal=True)
    half_change = 0.5 * float(end - start)
    if basis == "absolute value":
        limit = st.number_input(f"Threshold value of {property_name}", value=float(start + half_change), format="%.6g")
        target = float(limit)
    else:
        limit = st.number_input(f"Change in {property_name} from the predicted start ({start:.6g})",
                                value=float(half_change), format="%.6g")
        target = float(start + limit)
    extend = st.checkbox("Also search beyond the training range (extrapolation; no uncertainty band)", value=False)
    inside = np.linspace(lower, upper, 2001)
    result = time_to_threshold(inside, predict_values(entry, inside, ROOT / "reports/models"), target, rising, halfwidth)
    central = result["central"]
    extrapolated = False
    if central is None and extend:
        beyond = np.linspace(upper, 2.0 * upper, 2001)[1:]
        central = time_to_threshold(beyond, predict_values(entry, beyond, ROOT / "reports/models"), target, rising)["central"]
        extrapolated = central is not None
    verb = "reaches or exceeds" if rising else "falls to or below"
    if central is None:
        searched = 2.0 * upper if extend else upper
        st.info(f"The predicted {property_name} never {verb} {target:.6g} up to {_fmt_dose(searched, unit)}."
                + ("" if extend else " Tick the box to search beyond the training range."))
    else:
        st.metric(f"Estimated exposure until {property_name} {verb} {target:.6g}", _fmt_dose(central, unit))
        if extrapolated:
            st.error(f"OUT OF RANGE — this crossing lies beyond the deployed training maximum ({_fmt_dose(upper, unit)}). "
                     "It is an extrapolation with no calibrated uncertainty band.")
        elif result["band_available"]:
            earliest = _fmt_dose(result["earliest"], unit)
            latest = (_fmt_dose(result["latest"], unit) if result["latest"] is not None
                      else f"later than {_fmt_dose(upper, unit)} (the lower edge does not reach the threshold within the training range)")
            st.write(f"90% band from the conformal interval: **earliest {earliest}, latest {latest}**.")
        else:
            st.info("No uncertainty band: this model has no calibrated interval (too few training levels or residuals).")
    if assessment["unreliable"]:
        st.warning("This model is flagged UNRELIABLE above; treat the time-to-threshold estimate accordingly.")
    st.caption("The estimate is the first exposure at which the deployed model's curve reaches the threshold. "
               "The band uses where the upper and lower 90% interval edges cross it. It is a screening estimate "
               "for the published test conditions only, not a service-life prediction. The plot below shows "
               "the threshold and the estimate.")
    return {"target": target, "central": central, "extrapolated": extrapolated,
            "band_available": bool(result["band_available"]) and not extrapolated,
            "earliest": result["earliest"], "latest": result["latest"]}


if __name__ == "__main__":
    main()
