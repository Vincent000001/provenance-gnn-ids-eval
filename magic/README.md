# MAGIC × CADETS-E3 (full end-to-end re-inference)

Attacks MAGIC by injecting benign donor edges and **re-running real inference**
(re-embed + KNN), then measuring how many attack nodes drop below the
attack-frozen best-F1 threshold.

## Scripts
- `magic_attack.py` — main attack (`--donor {same_dst_type,random,...}`, budget, seeds).
- `magic_attack_random.py` — random-edge control (real benign edges, any type).

## Expected results (100 nodes × 5 seeds, CADETS-E3)
| donor | b=1 | b=4 | b=8 |
|---|---|---|---|
| `same_dst_type` (matched geometry) | 94.0% | 99.2% | 99.4% |
| `random` (random source + random edge type) | 6.0% | 0% | 0% |

Both donor sets carry near-equal attention mass (ηB ≈ 0.89): the reducer
algebra sets the class upper bound, the **encoder geometry** decides whether
the attack reaches it. See `results/`.
