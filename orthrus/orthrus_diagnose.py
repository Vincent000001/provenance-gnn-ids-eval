#!/usr/bin/env python
"""诊断 baseline TP=0 原因：GT 节点在分数排序中的位置如何？"""
import sys, csv
from pathlib import Path
from collections import defaultdict
sys.path.insert(0, "/root/autodl-tmp/repos/orthrus/src")

import argparse
from config import get_default_cfg
from labelling import get_ground_truth
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--test_dir", required=True)
ap.add_argument("--val_dir", required=True)
args_n = ap.parse_args()

cfg_args = argparse.Namespace(cpu=True, from_weights=True, seed=0, dataset="CADETS_E3")
cfg = get_default_cfg(cfg_args)
cfg.dataset.name = "CADETS_E3"
cfg._ground_truth_dir = "/root/autodl-tmp/repos/orthrus/Ground_Truth/darpa/darpa/"

gt_nids, _, _ = get_ground_truth(cfg)
print(f"GT count: {len(gt_nids)}")
print(f"GT sample: {sorted(gt_nids)[:10]}")

def read_rows(d):
    rows = []
    for p in sorted(Path(d).glob("*.csv")):
        with open(p) as f:
            r = csv.reader(f); next(r)
            for row in r:
                if len(row) < 7: continue
                try:
                    rows.append((float(row[0]), int(row[1]), int(row[2])))
                except: continue
    return rows

print("\nReading test CSVs ...")
test_rows = read_rows(args_n.test_dir)
print(f"Total edges in test: {len(test_rows)}")

# Build node->{losses}
node_losses = defaultdict(list)
for loss, s, d in test_rows:
    node_losses[s].append(loss)
    node_losses[d].append(loss)

# Reduce by max
node_max = {n: max(losses) for n, losses in node_losses.items()}
node_mean = {n: np.mean(losses) for n, losses in node_losses.items()}

# Sort by max score
sorted_by_max = sorted(node_max.items(), key=lambda x: -x[1])
sorted_by_mean = sorted(node_mean.items(), key=lambda x: -x[1])

print("\nTop-30 by max(edge-CE):")
for i, (n, s) in enumerate(sorted_by_max[:30]):
    mark = "✓ GT" if n in gt_nids else ""
    print(f"  rank {i+1:2d}: node {n:8d}  max={s:.4f}  {mark}")

print("\nGT node ranks in max-sorted list:")
gt_ranks_max = []
for i, (n, s) in enumerate(sorted_by_max):
    if n in gt_nids:
        gt_ranks_max.append((i+1, n, s))
print(f"  {len(gt_ranks_max)} of {len(gt_nids)} GT nodes appear in test set scoring")
for rank, n, s in gt_ranks_max[:30]:
    print(f"  rank {rank:6d}: node {n:8d}  max={s:.4f}")

# Validation threshold
val_rows = read_rows(args_n.val_dir)
val_losses = np.array([r[0] for r in val_rows])
val_max = val_losses.max()
val_mean = val_losses.mean()
print(f"\nVal-set thresholds:")
print(f"  max_val_loss = {val_max:.4f}")
print(f"  mean_val_loss = {val_mean:.4f}")
print(f"\nGT nodes above max_val_loss threshold ({val_max:.4f}):")
above = [(n, s) for rank, n, s in gt_ranks_max if s > val_max]
print(f"  {len(above)} of {len(gt_ranks_max)}")
