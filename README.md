# Polymer Weathering Property Predictor

Predict changes in polymer properties with weathering exposure and show when estimates
are unreliable. The target is ±10%; it is a target, not an established result.

Phase 1 supplies a documented data template and a read-only validator. Work on the
remaining phases follows the updated `AGENTS.md`, with local commits after each phase.

From this directory in PowerShell, with Python 3.11+:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m src.validate data/templates/weathering_measurements.csv --allow-empty
.\.venv\Scripts\python -m pytest -q
```

See [the field definitions and validation rules](docs/DATA_TEMPLATE.md),
[dataset provenance](data/SOURCES.md) and [recorded decisions](reports/DECISIONS.md).
The template is header-only. Invented test fixtures occur only in `tests/`.

Rebuild the Phase 2 database from the included, unchanged archive:

```powershell
.\.venv\Scripts\python -m src.ingest
```

`python -m src.download` retrieves the checksum-pinned archive if it is absent.
The rebuild is offline when `data/raw/netSEM_0.7.0.tar.gz` is present. It writes
`data/processed/weathering.db`, the standard CSV, counts and duplicate/missing-cell logs.
The standard CSV has 2,400 measurement rows across 14 material/property pairs.
No readings were removed: matches in distinct source cells may be genuine replicates.

Limitations: public data only, few materials, and no formulation or additive information.
Passing structural validation does not establish measurement authenticity or prediction quality.
