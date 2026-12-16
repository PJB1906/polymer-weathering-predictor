"""Conservative provenance-based deduplication; retain possible physical replicates."""
import itertools
import math

import pandas as pd

from src.validate import COLUMNS

LOG_COLUMNS = ["kind", "decision", "record_id", "other_record_id", "reason"]
LOCATOR = ["source_id", "source_row", "source_column"]


def clean_records(records: pd.DataFrame):
    kept = []
    seen = {}
    log = []
    for row in records.to_dict("records"):
        locator = tuple(row[k] for k in LOCATOR)
        if locator in seen:
            first = seen[locator]
            if any(not (pd.isna(row[k]) and pd.isna(first[k])) and row[k] != first[k] for k in COLUMNS):
                raise ValueError(f"Conflicting values for source locator {locator}")
            log.append(["exact_source_repeat", "removed", row["record_id"], first["record_id"],
                        "Same source cell ingested twice; not an independent measurement"])
        else:
            seen[locator] = row
            kept.append(row)
    cleaned = pd.DataFrame(kept, columns=records.columns)
    identity = [k for k in COLUMNS if k != "value"]
    for _, group in cleaned.groupby(identity, dropna=False, sort=False):
        for left, right in itertools.combinations(group.to_dict("records"), 2):
            if left["value"] == right["value"]:
                kind = "exact_reading_match"
            elif math.isclose(left["value"], right["value"], rel_tol=1e-6, abs_tol=1e-12):
                kind = "near_reading_match"
            else:
                continue
            log.append([kind, "retained", right["record_id"], left["record_id"],
                        "Different source cells; specimen identity unknown, possible genuine replicates"])
    return cleaned, pd.DataFrame(log, columns=LOG_COLUMNS)
