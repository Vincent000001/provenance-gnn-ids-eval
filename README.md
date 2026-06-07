# Provenance-GNN IDS: Reproduction & Benign-Edge Robustness Evaluation

A reproducibility and evaluation toolkit for **provenance-graph GNN intrusion
detectors**. It reproduces published detectors on the public **DARPA TC E3**
benchmark (CADETS / THEIA) and evaluates their robustness to a **benign-only,
problem-space attacker** that injects *audit-honest benign edges* — adding no
malicious edges, and never touching logs, model weights, or thresholds.

The harness sits **on top of** each detector's released code (it does not
re-implement or redistribute the detectors). For every system it provides the
attack/evaluation scripts, the candidate-selection ("funnel") logic, and the
raw result artifacts, so that a third party can reproduce the numbers exactly.

> **Threat model.** Score-free donor selection: the attacker selects benign
> donor edges *without* reading the detector's anomaly scores. This is the
> weakest realistic attacker and keeps the evaluation threat-model compliant.

## Reproduction depth — read this first (honest tiering)

Not all systems are reproduced to the same level. We state the exact depth so
nobody is misled:

| System | Detector reproduced? | Attack level | Reproduction tier |
|---|---|---|---|
| **MAGIC** | Yes — released code, real detection | **End-to-end re-inference** (re-embed + KNN) | **Full** (flagship) |
| **THREATRACE** | Yes — `test_darpatc` + `evaluate` | **End-to-end** (re-run test/eval) | **Full** |
| **ORTHRUS** | Yes — self-trained, real baseline TP cohort | **Loss-level simulation** (inject donor edges, hold existing per-edge losses, recompute the reducer algebra; **no GNN re-inference**) | Model reproduced; attack **isolates the reducer-algebra layer**, not a full re-inference attack |
| **KAIROS** | Yes — ran `evaluation` | End-to-end, but **single run (n=1), non-stealthy demo** | **Mechanism demonstration** |
| FLASH / NodLink / Velox | No | — | **Classified by source-code inspection only** (not reproduced) |

`MAGIC` and `THREATRACE` are the full end-to-end reproductions. `ORTHRUS` and
`KAIROS` carry the caveats above. `FLASH`, `NodLink`, and `Velox` are **not**
in this repository as reproductions — their classification is a code-reading
exercise, documented in [`docs/classification.md`](docs/classification.md).

## Layout

```
magic/        attack + evaluation scripts (end-to-end re-inference)
orthrus/      reducer-isolation (loss-level) attack + 2x2 factorial ablation
threatrace/   cohort selection + attack + evaluation
kairos/       single-run backfire / mechanism-demo evaluation
env/          per-system environment build scripts
scripts/      DARPA TC E3 data-download helpers
results/      raw result artifacts (JSON) from the runs in the paper
docs/         per-system reproduction walkthroughs + classification notes
```

## Datasets

This repo ships **no data**. All experiments use the public
[DARPA Transparent Computing Engagement 3](https://github.com/darpa-i2o/Transparent-Computing)
datasets (CADETS, THEIA). Use the helpers in `scripts/` to fetch them.

## Reproducing

Each system directory has a `README.md` with the exact steps:
build the environment (`env/`), fetch data (`scripts/`), run the baseline,
then run the attack/evaluation. Expected numbers are pinned in each walkthrough
and in `results/`.

## License

[MIT](LICENSE).

## Citation

A manuscript describing the architectural robustness taxonomy behind this
evaluation is under submission; citation details will be added upon
publication.
