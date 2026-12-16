# Dataset provenance

Downloaded **2026-12-16**. All measurements come from unmodified public `netSEM` 0.7.0
package data maintained by the SDLE Research Center, Case Western Reserve University.
No paper figures were digitized and no measurements were simulated or filled in.

- Package: [CRAN netSEM](https://cran.r-project.org/web/packages/netSEM/index.html).
- Original download: [netSEM_0.7.0.tar.gz](https://cran.r-project.org/src/contrib/netSEM_0.7.0.tar.gz).
- Local original: `data/raw/netSEM_0.7.0.tar.gz` (contains data, documentation and source).
- SHA-256: `1ef0113828d2baee27f4b75c8117620bb72b287604e7e05f734b2d639498e455`.
- Declared distribution licence: **GPL (>= 2)**, as recorded in the original
  `netSEM/DESCRIPTION` and on CRAN. The bundled datasets have no separate licence exception
  in their documentation. This project relies on that package distribution licence;
  no independent dataset-specific licence was located. Do not describe these data as CC BY.
  A copy of the [GPL version 2 text](../LICENSES/netSEM-GPL-2.0.txt) accompanies the archive.
- Machine-readable provenance and mappings: `data/manifest.json`. Raw bytes are checked
  before every rebuild. The archived package source is retained with the data.
- Dataset descriptions: [official reference manual](https://cran.r-project.org/web/packages/netSEM/refman/netSEM.html).

| source_id | Original archive member | Actual dimensions | Material | Exposure axis |
|---|---|---|---|---|
| netsem_0_7_0_acrylic | netSEM/data/acrylic.rda | 357 rows, 6 columns | PMMA acrylic | IrradTot, unit unreported |
| netsem_0_7_0_pet | netSEM/data/pet.rda | 35 rows, 6 columns | UV-stabilized PET film | Time, unit unreported in package |
| netsem_0_7_0_backsheet | netSEM/data/backsheet.rda | 110 rows, 5 columns | PET/PET/EVA backsheet | Hours, h |

The PET manual says 37 rows and `AbsEdge`; the actual file has 35 rows and `FundAbsEdge`.
Ingestion uses actual downloaded contents without renaming or manufacturing missing rows.

## Content and interpretation

**Acrylic:** `YI`, `IAD1`, `IAD2`, `IAD2p`, `IAD3`, with `IrradTot` as exposure coordinate.
The [package vignette](https://cran.r-project.org/web/packages/netSEM/vignettes/acrylic.html)
links [Murray et al. (2012)](https://doi.org/10.1117/1.JPE.2.022004). Package metadata
does not specify the coordinate's unit, grade or row-level exposure conditions.
The cited study includes multiple grades and light sources; the package rows cannot
be assigned to them. Those facts remain unknown. Data are retained for EDA, excluded
from models, and the EDA axis is explicitly labelled as a native coordinate with unknown unit.

**PET film:** `YI`, `FundAbsEdge`, `UVStabBleaching`, `Crystallization`, `ChainScission`.
The [PET vignette](https://cran.r-project.org/web/packages/netSEM/vignettes/pet.html)
identifies UV-stabilized film and ASTM G154 Cycle 4 UV/moisture exposure, but does not
state `Time` units. The related [IEA PVPS report, pp. 39–40](https://iea-pvps.org/wp-content/uploads/2021/07/Report-IEA%E2%80%93PVPS-T13-16_2021_Service_Life_Estimation_4_PV_Modules.pdf#page=40)
uses hours for its PET example without directly identifying this bundled object.
Even though the actual file has coordinates 0,168,...,1176, hours would be an attribution
inference. Leave `dose_unit` and `exposure_time_h` empty and exclude these rows from models.

**PET backsheet:** `YI`, `oxidation`, `hydrolysis`, `crystallization`.
The [backsheet vignette](https://cran.r-project.org/web/packages/netSEM/vignettes/Backsheet.html)
and `man/backsheet.Rd` establish PET/PET/EVA laminate, 85 deg C, 85% RH, no irradiance,
and **hours** of damp heat. Dose here means elapsed exposure time as a stress proxy,
not radiation energy. Both `dose` and `exposure_time_h` preserve the source `Hours`.
`crystallization` is explicitly an FTIR peak ratio (1340/1370 cm^-1); use `unit=ratio`.
Other property units are not stated explicitly and remain empty. `YI` is the source's
yellowness index; the other properties are source-defined spectroscopy metrics, not
tensile strength, haze or other unmeasured engineering properties.

No file supplies specimen IDs, commercial grades or measurement test standards.
ASTM G154 is retained as an exposure condition, not mislabelled as a property test standard.
Known UV stabilizer presence is qualitative context, not a complete additive formulation.
Same-dose rows may be replicates or repeated/paired readings; independence cannot be verified.

## Cleaning and traceability

Each nonmissing property cell becomes one long-form measurement. No scaling, averaging,
rounding, imputation or unit conversion changes measurements. Numerical R values are
read with `rdata`; binary floating-point values are retained. Raw missing cells are
listed separately, not invented. Additional database fields identify archive row position
(one-based) and source column; these are **source locators**, not specimen identifiers.

Exact repeated ingestion of the same source cell is removable. Exact or near-identical
readings in different source cells are logged and retained because deleting them could
remove genuine replicates. Near matches use relative tolerance 1e-6 and absolute tolerance
1e-12 at the same exposure/metadata; no values are rounded. See `reports/duplicate_log.csv`,
`reports/missing_measurements.csv` and per-material/property `reports/cleaning_counts.csv`.

## Alternative considered

[Strathclyde PET photo-oxidation data](https://doi.org/10.15129/38e49515-9d74-416e-a043-4637f08f0b15)
advertises CC BY 4.0 files. Automated access encountered an access challenge; no file
contents were verified or downloaded, and no measurements from it are used.
