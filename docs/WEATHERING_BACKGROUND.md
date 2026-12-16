# Weathering background

This note gives the domain context for the project: how polymers are weathered in the lab, how
exposure is quantified, what chemistry the measured properties track, and what transfers to
engineering thermoplastics. General background is marked as such. Project findings link to
[RESULTS.md](../reports/RESULTS.md).

## 1. Accelerated weathering methods

| Method | Standards | Light source and typical setting | Strengths and caveats |
|---|---|---|---|
| Fluorescent UV ("QUV") | ASTM G154, ISO 4892-3 | UVA-340 lamps match sunlight's short-wave UV edge (about 295–365 nm). G154 Cycle 1: 0.89 W/m²/nm at 340 nm, 8 h UV at 60 °C, then 4 h condensation at 50 °C. **Cycle 4** (used for the PET film here): 1.55 W/m²/nm at 340 nm and 70 °C, then 4 h condensation at 50 °C. | Cheap and fast, with a good short-wave UV match. No visible or IR light, so it is weak for colour fade. UVB-313 lamps emit below the solar cut-off and can trigger mechanisms that sunlight does not. |
| Xenon arc | ASTM G155, ISO 4892-2, SAE J2527 (automotive exterior) | Filtered full spectrum, e.g. daylight filters at about 0.35–0.55 W/m²/nm at 340 nm. G155 Cycle 1: 102 min light, then 18 min light with water spray, 63 °C black panel. | Closest spectral match to sunlight, including visible and IR heating. More expensive, and the filter choice (daylight vs window glass) changes the results. |
| Damp heat | IEC 61215 (MQT 13) | 85 °C, 85% RH, no light; typically 1000 h for PV modules. | Isolates hydrolysis and thermal processes. Used for the PET backsheet here. |
| Outdoor | ASTM G7, G24; ISO 877 | Benchmark sites: subtropical humid (e.g. Florida) and desert (e.g. Arizona). Concentrated sunlight: ASTM G90. | Real service conditions, but slow and variable from year to year. Needed to check lab–field correlation. |

## 2. Quantifying exposure

- **Radiant exposure (dose)** is irradiance integrated over time within a stated band, e.g.
  kJ/m²/nm at 340 nm or MJ/m² over 300–400 nm. Doses are only comparable within the same band
  and spectrum, which is why this project never merges different exposure units.
- **Reciprocity.** Bunsen–Roscoe reciprocity assumes damage depends only on dose (I·t). Many polymers
  instead follow a Schwarzschild form, damage ∝ f(I^p·t), with p < 1. Then doubling irradiance does
  not halve the time.
- **Temperature** effects are usually described with Arrhenius kinetics; **humidity** with Peck's
  model (rate ∝ RH^n·exp(−Ea/kT)). Light, heat and water interact, so these factors do not simply
  multiply.
- **Acceleration factors** convert lab hours to field years. They are specific to material, property
  and mechanism, and they fail when the lab spectrum triggers chemistry the sun does not.
  **This project does not convert lab hours to service life.** Its exposure axes are hours under one
  published cycle, used as a stress proxy.

## 3. Degradation chemistry behind the measured properties

- **PET** (this project's main data):
  - UV causes Norrish-type chain scission and photo-oxidation. Hydroxylated terephthalate products
    absorb near-UV and visible light, which is the yellowing.
  - Hydrolysis of the ester link is autocatalysed by carboxyl end groups. The "hydrolytically
    stabilized" grade in the source study works by end-capping those groups.
  - Chain scission lets shorter chains recrystallize ("chemi-crystallization"). This is the FTIR
    crystallinity metric here, and it relates to embrittlement and haze.
  - The UV-stabilized grade carries a benzoxazinone UV absorber that is itself consumed. Its
    absorbance at 340 nm ("UVStabBleaching") falls as the stabilizer is used up. **Project
    finding:** a first-order kinetic model, the textbook form for consumption of an additive,
    predicts this metric best when extrapolating (93% of held-out readings within ±10%).
- **Polycarbonate (BPA-PC)** (general background; no public PC data were found):
  - Under short-wavelength UV, PC undergoes **photo-Fries rearrangement** to phenyl salicylate and
    dihydroxybenzophenone structures, which absorb strongly and yellow the material.
  - Under longer-wavelength terrestrial light, **photo-oxidation** of the bisphenol-A unit also
    contributes. The balance depends on the spectrum, so lamp choice can change both the yellowing
    rate and how grades rank against each other.
  - Protection comes from UV absorbers (benzotriazoles, triazines) and, for sheet and glazing,
    UV-protective coatings or co-extruded cap layers. Property tracking: YI (ASTM E313), haze and
    transmission (ASTM D1003), colour ΔE (ASTM D2244).
- **PMMA:** the backbone is intrinsically UV-stable. Yellowing comes mainly from additives and
  impurities, and stabilization uses benzotriazole UV absorbers (e.g. the Tinuvin P identified in
  the SDLE studies) and HALS.
- **Polyolefins (PE, PP)** (general background):
  - Photo-oxidation goes through hydroperoxides and is tracked by the FTIR carbonyl index
    (about 1715 cm⁻¹).
  - HALS stabilizers scavenge radicals regeneratively.
  - End of life is usually a mechanical threshold, e.g. 50% retention of elongation at break.
    This is exactly the **time-to-threshold** question the app answers.

## 4. What transfers to an industrial setting

The pipeline is material-agnostic: data template → validated SQLite → whole-level validation →
calibrated intervals → time-to-threshold. With in-house data it could be extended with:

1. **Formulation descriptors** (stabilizer type and loading, grade, thickness, colour) as model
   inputs. The public data have no such variation, except qualitatively between three PET grades.
2. **Spectrally defined dose** (e.g. kJ/m²/nm at 340 nm) and **multiple irradiance and temperature
   levels**, so Schwarzschild and Arrhenius parameters can be fitted rather than assumed.
3. **Specimen IDs**, enabling mixed-effects models and genuinely specimen-independent validation.
4. **Outdoor exposure at reference sites** to estimate lab-to-field acceleration factors with
   uncertainty, instead of quoting a single factor.
5. **More exposure levels per study.** Most of the uncertainty here comes from having 4–8 levels.
