# Classification by source-code inspection (no reproduction)

Three of the surveyed detectors are **not reproduced** in this repository.
They are classified purely by reading the algebra of their final reducer in
the released source — which is sufficient, because the class behavior is an
algebraic property of the reducer, not a per-system empirical fact.

| System | Final reducer (from released code) | Class | Predicted behavior |
|---|---|---|---|
| **FLASH** | GraphSAGE `AGGREGATE_mean` → XGBoost | A (L¹-normalized mean) | dilutable by benign edges |
| **NodLink** | normalized aggregation | A | dilutable by benign edges |
| **Velox** | `max` (lightweight ORTHRUS derivative) | B (monotone non-decreasing) | immune to benign-edge injection |

For class **B** (e.g. Velox), immunity is a proposition-level structural
consequence — `max(A ∪ B) ≥ max(A)` — so an empirical attack is not required
to establish it. For class **A**, the dilution *direction* is empirically
anchored by the full reproductions (MAGIC, THREATRACE) in this repo.

These three are therefore documented here rather than shipped as
reproductions, to keep the repository's reproduction claims honest.
