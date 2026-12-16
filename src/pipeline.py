"""Rebuild the complete analysis offline from the included original archive."""
import argparse
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-notebook", action="store_true", help="skip notebook execution only")
    args = parser.parse_args()
    print("Loading analysis dependencies", flush=True)
    import pandas as pd
    from src.crossval import run_crossval
    from src.download import ROOT, verified_archive
    from src.eda import load_measurements, run_eda
    from src.evaluate import run_evaluation
    from src.intervals import deployed_halfwidths, run_intervals
    from src.ingest import rebuild
    from src.reporting import write_results
    # Missing raw input is an explicit failure; fetching remains a separate opt-in command.
    verified_archive()
    print("Rebuilding database", flush=True)
    rebuild()
    print("Running EDA", flush=True)
    run_eda()
    print("Fitting and evaluating fixed models on grouped dose splits", flush=True)
    data = load_measurements(ROOT / "data/processed/weathering.db")
    eligibility = pd.read_csv(ROOT / "reports/eligibility.csv", keep_default_na=False)
    run_evaluation(data, eligibility, ROOT / "reports")
    print("Cross-validating across all exposure levels", flush=True)
    run_crossval(data, eligibility, ROOT / "reports")
    print("Calibrating and checking 90% prediction intervals (about 2 minutes)", flush=True)
    run_intervals(data, eligibility, ROOT / "reports")
    deployed_halfwidths(data, eligibility, ROOT / "reports")
    write_results()
    if not args.skip_notebook:
        print("Executing EDA notebook", flush=True)
        subprocess.run([sys.executable, str(ROOT / "scripts/make_notebook.py"), "--execute"], cwd=ROOT, check=True)
    print("Reproduced database, EDA and actual held-out results. Run python -m pytest -q for checks.", flush=True)


if __name__ == "__main__":
    main()
