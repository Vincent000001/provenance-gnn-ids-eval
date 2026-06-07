# ORTHRUS × CADETS-E3 (reducer-isolation, loss-level)

A same-system ablation: flipping one config string (`threshold_method:
max_val_loss ↔ mean_val_loss`) switches the detector between class B (max) and
class A (mean) with all else fixed.

> **Attack level:** loss-level simulation — inject donor edges, hold the
> existing per-edge losses, recompute the node score under the reducer algebra.
> This isolates the *reducer-algebra layer*; it is **not** a GNN re-inference
> attack. Donors are selected **without** reading anomaly scores.

## Scripts
- `orthrus_attack_scorefree.py` — score-free reducer-isolation attack.
- `orthrus_2x2_factorial.py` — 2×2 factorial decoupling reducer vs threshold.

## Expected results (CADETS-E3)
- Cohort = all baseline TPs per reducer: **mean 52 / max 23** (no cherry-picking).
- **B (max): 0% escape at every budget** (structural immunity).
- **A (mean): escape rises monotonically with budget, up to 13.5%.**
- 2×2 factorial: under the real K-means pipeline the threshold calibration is
  inert; the reducer is the sole load-bearing factor.
