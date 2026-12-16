# Decisions

## Phase 1 — 2026-12-16

- Work through the brief's six phases in order and commit after each.
- Use the 13-field CSV interchange format. Require only source ID, property and value;
  preserve unknown metadata and issue modeling-eligibility warnings.
- Preserve all replicates at validation. No data downloads or measurements are part of the template.
- Use the installed Python 3.14 interpreter (satisfies 3.11+) in a project-local environment.
- Phase 1 uses the standard library; requirements also declare the requested stack for later phases.
- Predictive accuracy has not been evaluated at this stage. Source verification is in progress.
