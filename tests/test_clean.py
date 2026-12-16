import pandas as pd
import pytest

from src.clean import clean_records
from src.validate import COLUMNS


def record(locator=1, value=1.0):
    row = dict.fromkeys(COLUMNS, "")
    row.update(source_id="test", property="test-property", value=value,
               dose=0.0, record_id=f"test:{locator}", source_row=locator, source_column="test-property")
    return row


def test_remove_only_repeated_source_cell():
    row = record()
    repeat = {**row, "record_id": "test:ingested-again"}
    cleaned, log = clean_records(pd.DataFrame([row, repeat]))
    assert len(cleaned) == 1
    assert log.iloc[0].decision == "removed"
    assert "Same source cell" in log.iloc[0].reason


def test_keep_exact_and_near_readings_from_distinct_source_rows():
    cleaned, log = clean_records(pd.DataFrame([record(1), record(2), record(3, 1.0000001)]))
    assert len(cleaned) == 3
    assert set(log.decision) == {"retained"}
    assert set(log.kind) == {"exact_reading_match", "near_reading_match"}


def test_conflicting_source_cell_is_error():
    with pytest.raises(ValueError, match="Conflicting"):
        clean_records(pd.DataFrame([record(), record(value=2)]))


def test_same_missing_metadata_does_not_make_repeat_conflict():
    row = {**record(), "exposure_time_h": float("nan")}
    cleaned, log = clean_records(pd.DataFrame([row, row]))
    assert len(cleaned) == 1
    assert log.iloc[0].decision == "removed"
