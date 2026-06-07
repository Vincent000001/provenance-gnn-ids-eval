# THREATRACE × CADETS-E3 (full end-to-end)

Selects the flagged-malicious cohort, injects structurally-matched benign donor
edges, and re-runs `test_darpatc.py` + `evaluate_darpatc.py`.

## Scripts
- baseline runner, cohort-prep, and attack scripts (`threatrace_*_cadets.py`).

## Expected results (CADETS-E3)
- Clean global F = **0.96805**.
- Cohort = **5 EVENT_MMAP** flagged subjects.
- Bidirectional donor, budget 4: **5/5 cohort nodes removed**, global F ≈
  0.96778–0.96782 (flat across seeds).
- Outgoing-only control: **0/5** removed.
