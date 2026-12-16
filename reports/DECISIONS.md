# Decisions

## Phase 1 — 2026-12-16

- Work through the brief's six phases in order and commit after each.
- Use the 13-field CSV interchange format. Require only source ID, property and value;
  preserve unknown metadata and issue modeling-eligibility warnings.
- Preserve all replicates at validation. No data downloads or measurements are part of the template.
- Use the installed Python 3.14 interpreter (satisfies 3.11+) in a project-local environment.
- Phase 1 uses the standard library; requirements also declare the requested stack for later phases.
- Predictive accuracy has not been evaluated at this stage. Source verification is in progress.

## Phase 2 — 2026-12-16

- Use the original public netSEM 0.7.0 source archive and its declared GPL >=2
  distribution licence. Record the absence of separate dataset-specific licence evidence.
- Retain all three materials. Preserve actual columns and row counts, including the PET
  manual/file discrepancy (37 versus 35 rows; AbsEdge versus FundAbsEdge).
- Leave PET Time and acrylic IrradTot units unknown. Do not infer units from step sizes
  or related articles. Only damp-heat backsheet hours are directly established.
- Map backsheet Hours to dose in h as a documented time proxy; never merge it with
  radiation dose. Do not infer complete formulations or property units.
- Use one-based source row positions as traceability locators, never invented specimens.
- Remove only repeated ingestion of the identical source cell. Retain and log matches
  across different source cells, because specimen identity and independence are unknown.
- Log missing property cells instead of filling them. Flag near matches at rtol=1e-6,
  atol=1e-12 within the same exposure context, without modifying values.
- The rebuild produced 2,400 measurements (1,785 acrylic, 175 PET film, 440 backsheet).
  No measurement was missing, altered or removed; ambiguous matches are retained.
