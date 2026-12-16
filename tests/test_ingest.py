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
    assert records["test_standard"].eq("").all()
    film = records[records["material"] == "PET film"]
    # Hours and grade come from the documented originating study (Gok et al. 2019).
    assert film["dose_unit"].eq("h").all()
    assert film["grade"].eq("Tetoron HB3 (UV-stabilized, 50 um)").all()
    np.testing.assert_array_equal(film["dose"], film["exposure_time_h"])
    # The study design (7 samples, one withdrawn per 168 h step) fixes readings per level.
    per_level = film[film["property"] == "YI"].groupby("dose").size()
    assert per_level.index.tolist() == [168.0 * step for step in range(8)]
    assert per_level.tolist() == [7, 7, 6, 5, 4, 3, 2, 1]
    assert records.loc[records["material"] != "PET film", "grade"].eq("").all()
    acrylic = records[records["material"] == "PMMA acrylic"]
    assert acrylic["dose_unit"].eq("").all()
    assert acrylic["exposure_time_h"].isna().all()
    backsheet = records[records["material"] == "PET backsheet"]
    assert backsheet["dose_unit"].eq("h").all()
    np.testing.assert_array_equal(backsheet["dose"], backsheet["exposure_time_h"])
