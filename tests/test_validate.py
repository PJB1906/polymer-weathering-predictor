"""Small invented measurements are confined to tests."""
import csv

import pytest

from src.validate import COLUMNS, validate_file


def write_csv(tmp_path, rows, header=COLUMNS):
    path = tmp_path / "measurements.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def fixture_row(**changes):
    row = dict.fromkeys(COLUMNS, "")
    row.update(source_id="test-only", property="test-property", value="1.25")
    row.update(changes)
    return [row[name] for name in COLUMNS]


def test_unknowns_remain_empty_and_input_unchanged(tmp_path):
    path = write_csv(tmp_path, [fixture_row(dose="0")])
    before = path.read_bytes()
    report = validate_file(path)
    assert report.valid and report.rows == 1
    assert any("dose_unit is unknown" in w for w in report.warnings)
    assert path.read_bytes() == before


@pytest.mark.parametrize("field,value", [
    ("value", ""), ("property", ""), ("source_id", ""),
    ("value", "NaN"), ("value", "inf"), ("value", "1e9999"),
    ("value", "1e-9999"), ("value", "1_000"), ("value", "2 mm"),
    ("value", "1e" + "9" * 30),
    ("dose", "-1"), ("exposure_time_h", "-1e-9999"),
    ("value", " 2"), ("grade", " "),
])
def test_bad_cells_rejected(tmp_path, field, value):
    report = validate_file(write_csv(tmp_path, [fixture_row(**{field: value})]))
    assert not report.valid
    assert any(field in error for error in report.errors)


def test_signed_property_scientific_notation_and_zero_exposure(tmp_path):
    path = write_csv(tmp_path, [fixture_row(value="-1.2e-3", dose="0", exposure_time_h="0")])
    assert validate_file(path).valid


@pytest.mark.parametrize("header", [COLUMNS[:-1], COLUMNS + ("extra",), COLUMNS + ("value",)])
def test_bad_header_rejected(tmp_path, header):
    assert not validate_file(write_csv(tmp_path, [], header)).valid


def test_ragged_and_blank_rows_rejected(tmp_path):
    assert not validate_file(write_csv(tmp_path, [["short"], []])).valid


def test_empty_template_is_explicit(tmp_path):
    path = write_csv(tmp_path, [])
    assert not validate_file(path).valid
    assert validate_file(path, allow_empty=True).valid
    path.write_text("", encoding="utf-8")
    assert not validate_file(path, allow_empty=True).valid


def test_replicates_preserved(tmp_path):
    row = fixture_row(specimen_id="test-replicate")
    report = validate_file(write_csv(tmp_path, [row, row]))
    assert report.valid and report.rows == 2


def test_multiline_line_number_and_malformed_csv(tmp_path):
    path = write_csv(tmp_path, [fixture_row(exposure_conditions="test\nconditions"), fixture_row(dose="-2")])
    assert any("line 4: dose" in error for error in validate_file(path).errors)
    path.write_text(",".join(COLUMNS) + '\n"unterminated', encoding="utf-8")
    assert not validate_file(path).valid


def test_missing_file(tmp_path):
    assert not validate_file(tmp_path / "absent.csv").valid
