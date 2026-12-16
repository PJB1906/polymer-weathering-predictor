"""Check the real archive mapping without downloading or fabricating measurements."""
import numpy as np

from src.download import verified_archive
from src.ingest import load_records


def test_real_source_cell_counts_and_unknown_metadata():
    archive, manifest = verified_archive()
    records, missing, shapes = load_records(archive, manifest)
    assert len(records) == sum(shapes["rows"] * shapes["properties"]) == 2400
    assert missing.empty
    assert not records["record_id"].duplicated().any()
    assert records["specimen_id"].eq("").all()
    assert records["grade"].eq("").all()
    assert records["test_standard"].eq("").all()
    film = records[records["material"] == "PET film"]
    assert film["dose_unit"].eq("").all()
    assert film["exposure_time_h"].isna().all()
    backsheet = records[records["material"] == "PET backsheet"]
    assert backsheet["dose_unit"].eq("h").all()
    np.testing.assert_array_equal(backsheet["dose"], backsheet["exposure_time_h"])
