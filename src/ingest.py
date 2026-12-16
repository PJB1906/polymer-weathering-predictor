"""Rebuild SQLite and CSV from unchanged, checksum-verified package data."""
from __future__ import annotations

import argparse
import io
import json
import sqlite3
import tarfile
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd
import rdata

from src.clean import clean_records
from src.download import ROOT, verified_archive
from src.validate import COLUMNS, ValidationReport, validate_row


def load_records(archive: Path, manifest: dict):
    rows, missing, shapes = [], [], []
    with tarfile.open(archive) as package:
        for name, meta in manifest["datasets"].items():
            member = f"netSEM/data/{name}.rda"
            frame = rdata.read_rda(io.BytesIO(package.extractfile(member).read()))[name]
            shapes.append({"dataset": name, "rows": len(frame), "columns": len(frame.columns),
                           "properties": len(frame.columns) - 1, "axis": meta["axis"]})
            for position, (_, source_row) in enumerate(frame.iterrows(), start=1):
                axis = source_row[meta["axis"]]
                for prop in frame.columns:
                    if prop == meta["axis"]:
                        continue
                    value = source_row[prop]
                    record_id = f"{meta['source_id']}:{position}:{prop}"
                    if pd.isna(value):
                        missing.append({"record_id": record_id, "reason": "Missing source measurement; not filled"})
                        continue
                    row = dict.fromkeys(COLUMNS, "")
                    row.update(source_id=meta["source_id"], material=meta["material"],
                               grade=meta.get("grade", ""),
                               exposure_type=meta["exposure_type"],
                               exposure_conditions=meta["exposure_conditions"],
                               dose="" if pd.isna(axis) else repr(float(axis)),
                               dose_unit=meta["dose_unit"], property=prop, value=repr(float(value)))
                    if meta["time_in_hours"] and not pd.isna(axis):
                        row["exposure_time_h"] = repr(float(axis))
                    # Only this property has a ratio explicitly defined in the file's documentation.
                    if name == "backsheet" and prop == "crystallization":
                        row["unit"] = "ratio"
                    report = ValidationReport()
                    validate_row(row, position, report)
                    if report.errors:
                        raise ValueError(f"{member}: {'; '.join(report.errors)}")
                    for numeric in ("dose", "value", "exposure_time_h"):
                        row[numeric] = float(row[numeric]) if row[numeric] != "" else np.nan
                    row.update(record_id=record_id, source_row=position, source_column=prop)
                    rows.append(row)
    return pd.DataFrame(rows), pd.DataFrame(missing, columns=["record_id", "reason"]), pd.DataFrame(shapes)


def rebuild(raw_dir=ROOT / "data/raw", output_dir=ROOT / "data/processed", report_dir=ROOT / "reports"):
    archive, manifest = verified_archive(raw_dir)
    before, missing, shapes = load_records(archive, manifest)
    after, duplicates = clean_records(before)
    output_dir, report_dir = Path(output_dir), Path(report_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    counts = before.groupby(["material", "property"]).size().rename("before").to_frame()
    counts["after"] = after.groupby(["material", "property"]).size()
    counts["removed"] = counts["before"] - counts["after"]
    counts.reset_index().to_csv(report_dir / "cleaning_counts.csv", index=False)
    duplicates.to_csv(report_dir / "duplicate_log.csv", index=False)
    missing.to_csv(report_dir / "missing_measurements.csv", index=False)
    shapes.to_csv(report_dir / "raw_shapes.csv", index=False)
    after.to_csv(output_dir / "measurements.csv", index=False, columns=COLUMNS)
    db_path = output_dir / "weathering.db"
    temporary = output_dir / "weathering.build.db"
    if temporary.exists():
        temporary.unlink()
    with closing(sqlite3.connect(temporary)) as db, db:
        definitions = []
        for name in COLUMNS:
            kind = "REAL" if name in ("dose", "value", "exposure_time_h") else "TEXT"
            required = " NOT NULL" if name in ("source_id", "property", "value") else ""
            definitions.append(f'"{name}" {kind}{required}')
        db.execute("CREATE TABLE measurements (" + ",".join(definitions) +
                   ', record_id TEXT PRIMARY KEY, source_row INTEGER NOT NULL, source_column TEXT NOT NULL, '
                   'UNIQUE(source_id, source_row, source_column))')
        clean_sql = after.replace("", None)
        clean_sql.to_sql("measurements", db, if_exists="append", index=False)
        metadata = []
        for name, meta in manifest["datasets"].items():
            metadata.append({**meta, "dataset": name, "archive": manifest["filename"],
                             "download_url": manifest["url"], "sha256": manifest["sha256"],
                             "download_date": manifest["download_date"], "licence": manifest["licence"],
                             "licence_evidence": manifest["licence_evidence"]})
        pd.DataFrame(metadata).to_sql("sources", db, index=False)
        duplicates.to_sql("duplicate_log", db, index=False)
        missing.to_sql("missing_measurements", db, index=False)
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("SQLite integrity check failed")
        assert db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0] == len(after)
    temporary.replace(db_path)
    return counts.reset_index()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    print(rebuild(args.raw_dir, args.output_dir, args.report_dir).to_string(index=False))
