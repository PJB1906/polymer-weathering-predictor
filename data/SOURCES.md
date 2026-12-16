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
| netsem_0_7_0_pet | netSEM/data/pet.rda | 35 rows, 6 columns | UV-stabilized PET film (Tetoron HB3) | Time, h (unit from originating study) |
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

Attempt to resolve the acrylic unit and cohorts (checked 2026-12-16), with PMMA still excluded:

- The originating paper, [Murray, Bruckman, French 2012](https://doi.org/10.1117/1.JPE.2.022004),
  could not be read. The SPIE site served an empty page to automated access and a CAPTCHA in a
  browser; the CAPTCHA was not bypassed. The companion
  [MRS proceedings paper](https://doi.org/10.1557/opl.2012.1241) is paywalled; its abstract states
  only that three PMMA formulations were analyzed.
- A later study from the same lab, [Aung et al. (OSTI 2293644)](https://www.osti.gov/servlets/purl/2293644),
  reports UV photodose in MJ/m² (280–360 nm). It is a **different experiment**: six formulations,
  three exposures, steps 400–22,500 h, photodoses of 2,111–4,913 MJ/m². It states no public data.
  It suggests, but does not establish, that `IrradTot` is in MJ/m², so the unit stays unknown.
- The file's structure shows a second, independent problem. Rows follow two interleaved
  exposure ladders (0, 42.5, 84.4, 230.0, 313.2 and 0, 21.8, 63.8, 126.6, 345.0) with uneven
  counts (90 at zero, 2 at 313.2), and YI spread grows strongly with dose (SD 0.31 at zero,
  5.33 at 345.0). This is consistent with several unlabelled formulations and/or light sources.
  Even with a confirmed unit, one dose-response model would average stabilized and
  unstabilized PMMA. Rows are not split by inferred ladder or formulation, because that
  would be guessing.

**PET film:** `YI`, `FundAbsEdge`, `UVStabBleaching`, `Crystallization`, `ChainScission`.
The [PET vignette](https://cran.r-project.org/web/packages/netSEM/vignettes/pet.html)
identifies UV-stabilized film and ASTM G154 Cycle 4 UV/moisture exposure, but the package
does not state `Time` units. The unit, grade and cycle conditions come from the originating
study (accessed 2026-12-16):

- [Gok, Fagerholm, French, Bruckman (2019), *Temporal evolution and pathway models of
  poly(ethylene-terephthalate) degradation under multi-factor accelerated weathering
  exposures*, PLoS ONE 14(2): e0212258](https://doi.org/10.1371/journal.pone.0212258),
  CC BY 4.0. Its authors overlap the vignette authors (A. Gok, L. S. Bruckman, R. H. French),
  and it reports netSEM pathway models over the same variables: fundamental absorption
  edge at 312 nm, UV-stabilizer bleaching at 340 nm and the 975 cm^-1 crystallinity band.
- Time unit, quoted: "The total exposure time was 1176 hours for each exposure and step-wise
  evaluations were performed on all samples every 168 hours for seven steps." Seven samples
  per grade were assigned to each exposure, and "one sample from each grade was withdrawn
  from further exposure at each exposure step".
- Independent structural check: the file has exactly 7, 7, 6, 5, 4, 3, 2, 1 readings at
  0, 168, ..., 1176, which is what that withdrawal design produces (35 rows).
- Grade: the study's UV-stabilized grade is Dupont-Teijin Tetoron HB3, 50 um. The
  [2017 companion paper](https://doi.org/10.1371/journal.pone.0177614) (S1 Appendix, single
  NMR sample) reports a 1.5 wt% benzoxazinone UV absorber (Cyasorb UV 3638).
- Conditions: the package's "UV light and moisture" matches the study's CyclicQUV exposure,
  ASTM G154 Cycle 4: 8 h UVA-340 at 1.55 W/m2 at 340 nm and 70 deg C, then 4 h condensing
  humidity at 50 deg C in the dark.

`dose` and `exposure_time_h` therefore hold elapsed hours (unit `h`). Like the backsheet
hours, these are a time-based stress proxy, not radiant energy dose. No radiant dose is computed.

Neither paper publishes row-level measurements. Their supporting files (checked 2026-12-16)
are PDF appendices (composition, statistical methods, fitted coefficients, DSC, molecular
weight, end groups) and TIFF figures. The other grades and exposures in those studies are
therefore **not** available as data. Fitted equations are never used to generate values, and
no figures were digitized.

**PET backsheet:** `YI`, `oxidation`, `hydrolysis`, `crystallization`.
The [backsheet vignette](https://cran.r-project.org/web/packages/netSEM/vignettes/Backsheet.html)
and `man/backsheet.Rd` establish PET/PET/EVA laminate, 85 deg C, 85% RH, no irradiance,
and **hours** of damp heat. Dose here means elapsed exposure time as a stress proxy,
not radiation energy. Both `dose` and `exposure_time_h` preserve the source `Hours`.
`crystallization` is explicitly an FTIR peak ratio (1340/1370 cm^-1); use `unit=ratio`.
Other property units are not stated explicitly and remain empty. `YI` is the source's
yellowness index; the other properties are source-defined spectroscopy metrics, not
tensile strength, haze or other unmeasured engineering properties.

No file supplies specimen IDs or measurement test standards. Only the PET film grade is
known, and it comes from the originating study rather than the package.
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
