"""Create and optionally execute the reproducible EDA notebook."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import nbformat


ROOT = Path(__file__).resolve().parents[1]


def build_notebook():
    md, code = nbformat.v4.new_markdown_cell, nbformat.v4.new_code_cell
    notebook = nbformat.v4.new_notebook(cells=[
        md("""# Polymer weathering: exploratory analysis

This notebook reads the SQLite database rebuilt from immutable public source files.
Every point below is an ingested measurement. No measurement is synthesized,
interpolated, filled, smoothed, removed as an outlier, or modified here.

Source records and licence evidence are in `data/SOURCES.md`. Unknown metadata
remains missing. Each cohort keeps source, material, property, exposure conditions,
exposure type, dose units and property units separate. `h` is elapsed exposure
time used as a stress proxy, **not radiation energy dose**.
"""),
        code("""from pathlib import Path
import sys
from IPython.display import display, Markdown, Image
import pandas as pd

ROOT = Path.cwd()
if not (ROOT / 'src').is_dir():
    ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))
from src.eda import load_measurements, run_eda

measurements = load_measurements(ROOT / 'data/processed/weathering.db')
outputs = run_eda(ROOT / 'data/processed/weathering.db', ROOT / 'reports')
display(Markdown(f'**Measured rows in database: {len(measurements):,}.**'))
display(measurements.groupby(['material', 'property'], dropna=False).size().rename('rows').reset_index())
"""),
        md("""## Missing values and sample counts

Missing specimen IDs mean physical replicates cannot be confirmed. Missing
grades and exposure labels are not guessed. A source coordinate with unknown
units remains available for description but is excluded from physical-dose models.
"""),
        code("""display(outputs['missingness'])
display(outputs['eda_summary'][[
    'source_id', 'material', 'property', 'exposure_type', 'dose_unit',
    'rows', 'usable_rows', 'dose_levels', 'dose_min', 'dose_max'
]])
"""),
        md("""## Property against exposure coordinate

All source cohorts are plotted separately. Plots whose units or exposure labels
are unknown show source coordinates only; they do not establish comparable dose.
"""),
        code("""figures = pd.read_csv(ROOT / 'reports/figure_manifest.csv')
for _, figure in figures.iterrows():
    display(Image(filename=str(ROOT / 'reports' / figure['figure'])))
"""),
        md("""## Same-dose spread and noise-floor diagnostic

For groups containing at least two readings at the same exposure coordinate,
the diagnostic counts readings within `0.10 * abs(group median)` of that median.
Singleton groups are excluded. A group is near zero when its absolute median
is at most `max(1e-12, 0.01 * median(abs(all cohort values)))`. Near-zero groups
are excluded from relative-error counts; their absolute deviations are retained.
The aggregate share is weighted by reading count.

Because specimen IDs are unavailable, this is **same-dose spread as a replicate
proxy**, not confirmed measurement noise or a proven bound on achievable accuracy.
The later reliability flag uses a share below 0.80 as a warning threshold. This
EDA describes all measurements and does not fit or tune predictive models.
"""),
        code("""display(outputs['replicate_groups'][[
    'source_id', 'property', 'dose', 'n', 'median', 'std',
    'mean_absolute_deviation', 'max_absolute_deviation',
    'near_zero_median', 'within_10pct_share'
]])
display(outputs['eda_summary'][[
    'source_id', 'property', 'same_dose_rows', 'relative_noise_n',
    'near_zero_excluded_rows', 'noise_floor'
]])
"""),
        md("""## Outlier flags

Values outside `[Q1 - 1.5 IQR, Q3 + 1.5 IQR]` within each cohort are flagged
for review. Genuine weathering trends can trigger these descriptive flags.
Every flagged measurement remains in the database and modeling input.
"""),
        code("""display(outputs['outliers'])
display(Markdown(f\"**IQR flags retained: {len(outputs['outliers'])}.**\"))
"""),
        md("""## Which material/property pairs have enough data to model?

Minimum criteria are at least **12 measured rows**, **4 distinct exposure levels**,
a reported dose unit and a reported per-row exposure type. These are feasibility
criteria, not evidence that the ±10% target will be achieved. Four dose levels
permit only very small held-out interpolation/extrapolation tests.
"""),
        code("""eligibility = outputs['eligibility']
display(eligibility[[
    'material', 'property', 'exposure_type', 'dose_unit', 'rows',
    'dose_levels', 'noise_floor', 'eligible', 'reason'
]])
accepted = eligibility[eligibility['eligible']]
rejected = eligibility[~eligibility['eligible']]
lines = ['### Data-based conclusion', '']
if accepted.empty:
    lines.append('No material/property cohort meets the documented modeling criteria.')
else:
    lines.append(f\"{len(accepted)} cohorts meet the minimum modeling criteria:\")
    lines += [f\"- {row.material} / {row.property}: {row.rows} rows at {row.dose_levels} levels; {row.exposure_type}; coordinate unit {row.dose_unit}.\"
              for row in accepted.itertuples()]
lines += ['', f'{len(rejected)} cohorts are excluded:']
lines += [f\"- {row.material} / {row.property}: {row.reason}.\" for row in rejected.itertuples()]
lines += ['', 'Qualifying cohorts describe only their published conditions: PET backsheet damp heat '
          '(85 deg C, 85% RH) and UV-stabilized PET film under ASTM G154 Cycle 4 cyclic QUV, whose hours '
          'are documented by the originating study (Gok et al. 2019). '
          'Missing physical specimen identities limit the replicate interpretation. '
          'PMMA acrylic measurements remain archived but their undocumented '
          'physical coordinate unit prevents a trustworthy dose-input model. '
          'Held-out model performance, failures and the ±10% target are evaluated separately in reports/RESULTS.md.']
display(Markdown('\\n'.join(lines)))
"""),
    ])
    notebook.metadata["kernelspec"] = {
        "display_name": "Python 3 (project environment)", "language": "python", "name": "python3",
    }
    notebook.metadata["language_info"] = {"name": "python", "version": sys.version.split()[0]}
    return notebook


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    notebook = build_notebook()
    path = ROOT / "notebooks/01_eda.ipynb"
    path.parent.mkdir(parents=True, exist_ok=True)
    if args.execute:
        from nbclient import NotebookClient
        client = NotebookClient(notebook, kernel_name="python3", timeout=300,
                                startup_timeout=300,
                                resources={"metadata": {"path": str(ROOT)}})
        # Keep manager ownership in nbclient so success and failure both clean up
        # the kernel. Use this environment instead of a globally registered Python.
        client.km = client.create_kernel_manager()
        client.km.kernel_spec.argv = [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"]
        client.execute()
    nbformat.write(notebook, path)
    print(f"{'Executed and wrote' if args.execute else 'Wrote'} {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
