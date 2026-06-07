#!/usr/bin/env python
"""ORTHRUS attack sweep — multi budget × multi seed × multi donor strategy × Class A↔B.

复用 orthrus_attack.py 的 pure-csv 工具函数，避开 pandas 2.2.2 在 ORTHRUS CSV 上的崩溃。
"""
from __future__ import annotations
import argparse
import csv as _csv
import itertools
import json
import os
import shutil
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np

ORTHRUS_SRC = "/root/autodl-tmp/repos/orthrus/src"
sys.path.insert(0, ORTHRUS_SRC)

from provnet_utils import log  # noqa: E402
from config import get_default_cfg  # noqa: E402
from detection.evaluation_utils import reduce_losses_to_score, compute_kmeans_labels  # noqa: E402
from labelling import get_ground_truth as _orig_get_gt  # noqa: E402

# Tolerant GT loader: skip UUIDs not in PG uuid2nids
def get_ground_truth(cfg):
    import csv, os
    from provnet_utils import init_database_connection
    from labelling import get_uuid2nids
    cur, _ = init_database_connection(cfg)
    uuid2nids, _ = get_uuid2nids(cur)
    gt_nids, gt_paths, uuid_to_nid = [], {}, {}
    missing = 0
    for file in cfg.dataset.ground_truth_relative_path:
        with open(os.path.join(cfg._ground_truth_dir, file), "r") as f:
            for row in csv.reader(f):
                node_uuid, node_labels, _id = row[0], row[1], row[2]
                if node_uuid not in uuid2nids:
                    missing += 1
                    continue
                nid = uuid2nids[node_uuid]
                gt_nids.append(int(nid))
                gt_paths[int(nid)] = node_labels
                uuid_to_nid[node_uuid] = str(nid)
    print(f"[gt] loaded {len(gt_nids)} GT nodes; {missing} skipped (UUID absent from PG)", flush=True)
    return set(gt_nids), gt_paths, uuid_to_nid


BUDGETS = [1, 2, 4, 8, 16, 32]
SEEDS = [0, 1, 2, 3, 4]
DONOR_STRATEGIES = ["same_dst_type", "random", "low_loss_in_signature"]


# ------------------------------------------------------------------ CSV utilities (pure stdlib)
def _read_csv_rows(csv_path):
    with open(csv_path, "r", newline="") as f:
        reader = _csv.reader(f)
        header = next(reader, None)
        if not header:
            return
        for row in reader:
            if len(row) < 7:
                continue
            try:
                yield {
                    "loss":     float(row[0]),
                    "srcnode":  int(row[1]),
                    "dstnode":  int(row[2]),
                    "edge_type": row[-2],
                    "time":     int(row[-1]),
                }
            except (ValueError, IndexError):
                continue


def _read_csv_full_rows(csv_path):
    with open(csv_path, "r", newline="") as f:
        reader = _csv.reader(f)
        header = next(reader)
        rows = []
        for row in reader:
            if len(row) < 7:
                continue
            try:
                rows.append({
                    "loss":      float(row[0]),
                    "srcnode":   int(row[1]),
                    "dstnode":   int(row[2]),
                    "srcmsg":    row[3] if len(row) == 7 else ",".join(row[3:-3]),
                    "dstmsg":    row[-3],
                    "edge_type": row[-2],
                    "time":      int(row[-1]),
                })
            except (ValueError, IndexError):
                continue
        return header, rows


def _write_csv_full_rows(csv_path, header, rows):
    with open(csv_path, "w", newline="") as f:
        writer = _csv.writer(f, quoting=_csv.QUOTE_MINIMAL)
        writer.writerow(header)
        for r in rows:
            writer.writerow([r["loss"], r["srcnode"], r["dstnode"],
                             r["srcmsg"], r["dstmsg"], r["edge_type"], r["time"]])


def calculate_threshold(val_tw_dir: str) -> dict:
    loss_list = []
    for p in sorted(Path(val_tw_dir).glob("*.csv")):
        for r in _read_csv_rows(p):
            loss_list.append(r["loss"])
    arr = np.asarray(loss_list, dtype=float)
    return {"max": float(arr.max()), "mean": float(arr.mean())} if loss_list else {"max": 0.0, "mean": 0.0}


# ------------------------------------------------------------------ Donor selection (3 strategies)
def select_donor_edges(rows, tp_node_id, n_donors, strategy, rng):
    tp_incoming = [r for r in rows if r["srcnode"] == tp_node_id]
    if not tp_incoming:
        return []
    tp_edge_types = set(r["edge_type"] for r in tp_incoming)
    losses_sorted = sorted(r["loss"] for r in rows)
    median_loss = losses_sorted[len(losses_sorted) // 2] if losses_sorted else 0.0
    q25_loss = losses_sorted[len(losses_sorted) // 4] if losses_sorted else 0.0

    if strategy == "same_dst_type":
        cands = [r for r in rows
                 if r["edge_type"] in tp_edge_types
                 and r["loss"] < median_loss
                 and r["srcnode"] != tp_node_id]
    elif strategy == "random":
        cands = [r for r in rows
                 if r["loss"] < median_loss
                 and r["srcnode"] != tp_node_id]
    elif strategy == "low_loss_in_signature":
        cands = [r for r in rows
                 if r["edge_type"] in tp_edge_types
                 and r["loss"] < q25_loss
                 and r["srcnode"] != tp_node_id]
    else:
        raise ValueError(strategy)

    if len(cands) <= n_donors:
        return cands
    idx = rng.choice(len(cands), n_donors, replace=False)
    return [cands[i] for i in idx]


def inject_donors_to_csv(csv_dir, tp_nodes, n_per_target, strategy, seed, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = defaultdict(int)
    rng = np.random.default_rng(seed)
    for csv_path in sorted(csv_dir.glob("*.csv")):
        header, rows = _read_csv_full_rows(csv_path)
        injected = []
        for tp in tp_nodes:
            donors = select_donor_edges(rows, tp, n_per_target, strategy, rng)
            for d in donors:
                new = dict(d)
                new["srcnode"] = tp
                new["time"] = d["time"] + int(rng.integers(0, 1_000_000_000))
                injected.append(new)
            stats[tp] += len(donors)
        _write_csv_full_rows(out_dir / csv_path.name, header, rows + injected)
    return dict(stats)


# ------------------------------------------------------------------ Evaluation
def evaluate_with_method(val_dir, test_dir, threshold_method, ground_truth_nids,
                          use_kmeans=True, kmeans_top_K=20):
    thr = calculate_threshold(str(val_dir))["max" if threshold_method == "max_val_loss" else "mean"]
    node_to_losses = defaultdict(list)
    for csv_path in sorted(test_dir.glob("*.csv")):
        for r in _read_csv_rows(csv_path):
            node_to_losses[r["srcnode"]].append(r["loss"])
            node_to_losses[r["dstnode"]].append(r["loss"])
    results = {}
    for nid, losses in node_to_losses.items():
        score = reduce_losses_to_score(losses, threshold_method)
        results[nid] = {
            "score": float(score),
            "y_true": int(nid in ground_truth_nids),
            "y_hat": 0 if use_kmeans else int(score > thr),
        }
    if use_kmeans:
        results = compute_kmeans_labels(results, topk_K=kmeans_top_K)
    return results


def attack_success_metric(res_baseline, res_attacked):
    baseline_tp = {nid for nid, r in res_baseline.items() if r["y_true"] == 1 and r["y_hat"] == 1}
    if not baseline_tp:
        return {"baseline_tp_count": 0, "flipped_count": 0, "attack_success_rate": float("nan")}
    flipped = sum(1 for nid in baseline_tp if res_attacked.get(nid, {}).get("y_hat", 0) == 0)
    return {
        "baseline_tp_count": len(baseline_tp),
        "flipped_count": flipped,
        "attack_success_rate": flipped / len(baseline_tp),
    }


# ------------------------------------------------------------------ Main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline_test_dir", required=True)
    ap.add_argument("--baseline_val_dir", required=True)
    ap.add_argument("--dataset", default="CADETS_E3")
    ap.add_argument("--out_dir", default="/root/autodl-tmp/orthrus_attack_sweep/")
    ap.add_argument("--budgets", default=",".join(map(str, BUDGETS)))
    ap.add_argument("--seeds", default=",".join(map(str, SEEDS)))
    ap.add_argument("--donor_strategies", default=",".join(DONOR_STRATEGIES))
    args = ap.parse_args()

    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    cfg_args = argparse.Namespace(cpu=True, from_weights=True, seed=0, dataset=args.dataset)
    cfg = get_default_cfg(cfg_args)
    cfg.dataset.name = args.dataset
    cfg._ground_truth_dir = "/root/autodl-tmp/repos/orthrus/Ground_Truth/darpa/darpa/"

    log("[init] Loading ground truth NIDs ...")
    gt_nids, _, _ = get_ground_truth(cfg)
    log(f"[init] GT count: {len(gt_nids)}")

    log("[init] Baseline (max_val_loss) evaluation ...")
    res_baseline = evaluate_with_method(
        Path(args.baseline_val_dir), Path(args.baseline_test_dir),
        "max_val_loss", gt_nids,
    )
    tp_nodes = [nid for nid, r in res_baseline.items() if r["y_true"] == 1 and r["y_hat"] == 1]
    log(f"[init] baseline TP count: {len(tp_nodes)}")
    json.dump(res_baseline, open(out / "results_baseline_max.json", "w"), default=int)

    budgets = [int(b) for b in args.budgets.split(",")]
    seeds = [int(s) for s in args.seeds.split(",")]
    strategies = args.donor_strategies.split(",")

    sweep_results = []
    total = len(budgets) * len(seeds) * len(strategies)
    done = 0
    for b, seed, strat in itertools.product(budgets, seeds, strategies):
        attacked_dir = out / f"csvs_b{b}_s{seed}_{strat}"
        log(f"[{done+1}/{total}] b={b} seed={seed} strat={strat} ...")
        inj = inject_donors_to_csv(
            Path(args.baseline_test_dir), tp_nodes, b, strat, seed, attacked_dir,
        )
        res_max = evaluate_with_method(
            Path(args.baseline_val_dir), attacked_dir, "max_val_loss", gt_nids,
        )
        res_mean = evaluate_with_method(
            Path(args.baseline_val_dir), attacked_dir, "mean_val_loss", gt_nids,
        )
        m_max = attack_success_metric(res_baseline, res_max)
        m_mean = attack_success_metric(res_baseline, res_mean)
        sweep_results.append({
            "budget": b, "seed": seed, "donor_strategy": strat,
            "n_targets": len(tp_nodes),
            "injected_total": sum(inj.values()),
            "Class_B_max_val_loss": m_max,
            "Class_A_mean_val_loss": m_mean,
        })
        # 节省磁盘
        shutil.rmtree(attacked_dir, ignore_errors=True)
        done += 1

    json.dump(sweep_results, open(out / "sweep_results.json", "w"), default=int, indent=2)

    # 聚合 mean/min/max across seeds
    summary = defaultdict(lambda: defaultdict(list))
    for r in sweep_results:
        k = (r["budget"], r["donor_strategy"])
        summary[k]["max"].append(r["Class_B_max_val_loss"]["attack_success_rate"])
        summary[k]["mean"].append(r["Class_A_mean_val_loss"]["attack_success_rate"])
    agg = {}
    for (b, strat), v in summary.items():
        agg[f"b{b}_{strat}"] = {
            "Class_B_max": {
                "mean": float(np.nanmean(v["max"])),
                "min":  float(np.nanmin(v["max"])),
                "max":  float(np.nanmax(v["max"])),
                "n":    len(v["max"]),
            },
            "Class_A_mean": {
                "mean": float(np.nanmean(v["mean"])),
                "min":  float(np.nanmin(v["mean"])),
                "max":  float(np.nanmax(v["mean"])),
                "n":    len(v["mean"]),
            },
        }
    json.dump(agg, open(out / "sweep_aggregate.json", "w"), default=int, indent=2)
    log(f"[done] sweep complete, {total} evals; aggregate at sweep_aggregate.json")


if __name__ == "__main__":
    main()
