# Verification — 2026-12-16

Verified on Windows with Python 3.14.7. Package versions are recorded in
`environment.json` and `requirements-lock.txt`.

| Check | Observed result |
|---|---|
| Environment | Created a clean project `.venv`; installed `requirements.txt`; `pip check` reported no broken requirements |
| Original source | SHA-256 still matches the pinned public archive after rebuilds |
| Fresh local Git clone | Started without generated model artifacts and ran `python -m src.pipeline` successfully, exit 0 |
| Database and numerical outputs | Rebuilt SQLite database, standard measurements, metrics, test predictions and split assignments matched the committed run |
| Executed notebook | Six code cells executed; zero error outputs; final conclusion identifies four qualifying backsheet cohorts and ten excluded cohorts |
| Model benchmark | 40 result rows, 0 failed fits/predictions, 0 emitted fit warnings; poor accuracy remains in the report |
| Complete test suite in the clone | `python -m pytest -q`: **78 passed in 97.58 seconds**, no skips |
| Browser check | Default prediction, measured-data plot element and reliability warning rendered; 2000 h request produced `OUT OF RANGE` |
| App interaction tests | Default linear model, both protocols, changed conditions, high dose, all five model choices, material exclusions, no fitting during inference and missing-artifact guidance passed |
| EDA visual review | Two representative figures inspected; 14 cohort figures generated separately |

The fresh clone reused the clean project environment installed earlier in this run;
it did not reuse generated model artifacts. No external login, model service or GPU
was used. Notebook startup was adjusted after a cold-start timeout, and the complete
workflow was rerun successfully with kernel cleanup enabled.

These checks establish reproducibility and the stated correctness boundaries. They
do not establish the ±10% prediction target, which was not achieved consistently,
or validity on other exposure conditions, materials, formulations or platforms.

The repository was verified before publication; see `DECISIONS.md` for the destination.
