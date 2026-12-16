# Weathering measurement template

Version 1. One row is one **reported measurement**, not an average or an interpolated value.
The [blank CSV](../data/templates/weathering_measurements.csv) intentionally contains only a header.
CSV uses UTF-8 (a BOM is accepted), comma delimiters and decimal points; quote cells
containing commas or newlines. All 13 columns must occur once; their order may vary.

| Field | Content | Required? |
|---|---|---|
| source_id | Stable dataset/paper key recorded in `data/SOURCES.md` | Yes |
| material | PET film, PMMA acrylic, PET backsheet, or source-supported material identity | If known |
| grade | Reported polymer grade | If known |
| specimen_id | Reported physical sample ID; never invent one | If known |
| exposure_type | Reported exposure type, e.g. UV, damp heat, outdoor | If known |
| exposure_conditions | Source-supported irradiance, wavelength, temperature, humidity and cycle; include units | If known |
| exposure_time_h | Reported exposure duration expressed in hours | If known |
| dose | Reported cumulative exposure; keep original basis and units | If known |
| dose_unit | Unit and basis of dose | If known |
| property | Name of the measured property | Yes |
| value | Reported numerical measurement | Yes |
| unit | Reported property unit; explicit `dimensionless` only when supported | If known |
| test_standard | Reported measurement standard | If known |

`source_id`, `property` and `value` are the minimum anchors of a measurement.
An entry without these is incomplete and must be resolved against its source before loading.
Every other unknown stays an empty cell. Do not use guessed values, zero as a missing
marker, or textual missing markers. Text is retained literally; the validator cannot
tell whether a free-text label is a genuine source label or a missing-value marker.
Do not put surrounding whitespace in cells. Do not replace missing units with a guess.

Numbers may use scientific notation, must be finite and representable as Python floats,
and must not contain units, thousands separators or uncertainty intervals.
Time and dose must be nonnegative; zero is a valid unexposed measurement.
Signed property values are allowed because property-specific bounds require source evidence.
The validator does not reject outliers based on their magnitude.

Missing material, exposure type, dose, dose unit or property unit produces warnings,
not invented metadata. Such records require an eligibility review before modeling.
Time is not automatically a radiation dose. A source-documented elapsed-time exposure
axis may be modeled in hours separately from energy dose, with that distinction recorded.
Never combine incompatible dose units or exposure conditions.

Preserve replicates, including identical readings. Phase 1 never removes records.
Source row locators and transformation/duplicate logs will be maintained separately
by ingestion, so the 13-field interchange format remains stable. Purely representational
unit conversions must be exact, documented and derived in code; raw downloads stay unchanged.

Run `python -m src.validate path/to/measurements.csv`. It exits 1 for bad rows,
bad headers, unreadable files or empty datasets, and 0 when no structural errors occur.
Use `--allow-empty` to check the header-only template. Diagnostics use physical CSV
line numbers, including quoted multiline cells. Validation never rewrites its input.
A passing check does not establish public availability, licence, scientific validity,
modeling eligibility or the ±10% accuracy target.
