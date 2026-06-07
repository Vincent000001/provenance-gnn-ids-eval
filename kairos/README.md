# KAIROS × CADETS-E3 (mechanism demonstration, single run)

Demonstrates the **backfire** direction of a relative-threshold (μ + kσ count)
reducer: injecting low-score benign edges lowers the per-window threshold, so
previously sub-threshold edges cross it.

> **Reproduction tier:** single run (n=1), non-stealthy injection — a
> directional mechanism demo, *not* a multi-seed robustness result.

## Expected result (CADETS-E3, attack day)
- Queue anomaly score: **811.74 → 892.92** (+10%), with new anomalous queues
  generated under benign dilution.
