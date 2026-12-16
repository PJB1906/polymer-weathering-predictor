"""Read-only validation of the long-form measurement CSV. No data are repaired."""
from __future__ import annotations

import argparse
import csv
import math
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

COLUMNS = (
    "source_id", "material", "grade", "specimen_id", "exposure_type",
    "exposure_conditions", "exposure_time_h", "dose", "dose_unit",
    "property", "value", "unit", "test_standard",
)
REQUIRED = ("source_id", "property", "value")
NUMERIC = ("exposure_time_h", "dose", "value")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")


@dataclass
class ValidationReport:
    rows: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors


def validate_row(row: dict[str, str], line: int, report: ValidationReport) -> None:
    for name in REQUIRED:
        if not row[name]:
            report.errors.append(f"line {line}: {name} is required for a measurement")
    for name, raw in row.items():
        if raw != raw.strip():
            report.errors.append(f"line {line}: {name} has surrounding whitespace; unknowns must be empty")
        if "\x00" in raw:
            report.errors.append(f"line {line}: {name} contains a NUL character")
    for name in NUMERIC:
        raw = row[name]
        if not raw:
            continue
        if not NUMBER.fullmatch(raw):
            report.errors.append(f"line {line}: {name} must be a finite decimal number")
            continue
        try:
            number = float(raw)
            exact = Decimal(raw)
        except (ValueError, OverflowError, InvalidOperation):
            report.errors.append(f"line {line}: {name} is outside finite float range")
            continue
        if not math.isfinite(number) or (number == 0 and exact != 0):
            report.errors.append(f"line {line}: {name} is outside finite float range")
        if name != "value" and exact < 0:
            report.errors.append(f"line {line}: {name} must be nonnegative")
    for name in ("material", "exposure_type", "dose", "dose_unit", "unit"):
        if not row[name]:
            report.warnings.append(f"line {line}: {name} is unknown; later modeling needs a documented eligibility review")


def validate_file(path: str | Path, *, allow_empty: bool = False) -> ValidationReport:
    report = ValidationReport()
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            header = next(reader, None)
            if header is None:
                report.errors.append("CSV is empty: missing header")
                return report
            if len(header) != len(set(header)):
                report.errors.append("header contains duplicate columns")
            missing = set(COLUMNS) - set(header)
            extra = set(header) - set(COLUMNS)
            if missing:
                report.errors.append(f"missing columns: {', '.join(sorted(missing))}")
            if extra:
                report.errors.append(f"unexpected columns: {', '.join(sorted(extra))}")
            if report.errors:
                return report
            while True:
                line = reader.line_num + 1
                cells = next(reader, None)
                if cells is None:
                    break
                report.rows += 1
                if len(cells) != len(header):
                    report.errors.append(f"line {line}: expected {len(header)} cells, found {len(cells)}")
                    continue
                validate_row(dict(zip(header, cells)), line, report)
            if report.rows == 0 and not allow_empty:
                report.errors.append("no measurements: use --allow-empty only to check a blank template")
    except (OSError, UnicodeError, csv.Error) as exc:
        report.errors.append(f"could not read CSV: {exc}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--allow-empty", action="store_true", help="accept header-only template")
    args = parser.parse_args()
    report = validate_file(args.path, allow_empty=args.allow_empty)
    for error in report.errors:
        print(f"ERROR {error}")
    for warning in report.warnings:
        print(f"WARNING {warning}")
    print(f"{report.rows} rows; {len(report.errors)} errors; {len(report.warnings)} warnings")
    print("Structural validation only; provenance, physical validity and predictive accuracy are not established.")
    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
