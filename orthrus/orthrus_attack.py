#!/usr/bin/env python
"""ORTHRUS Class B↔A single-knob ablation attack harness.

Goal: 同一系统（ORTHRUS）、同一权重、同一注入边集，仅切 `threshold_method`
(`max_val_loss` ↔ `mean_val_loss`)，验证 AMB 定理 B（max-form 免疫）vs
定理 A（mean-form 稀释脆弱）。

执行步骤（待 ingest + baseline 完成后运行）：
1. 加载 baseline 产出的 edge-level CSV（`gnn_testing/test/.../*.csv`）
2. 加载 baseline 节点评估结果（y_hat under `max_val_loss`）→ 找 TP malicious 节点
3. 对每个 TP，从同一图选 N 条 donor benign 边（same edge_type + 相近 dst_type）
4. 把 donor 边追加到 CSV，srcnode 改为 TP 节点 id，dstnode 保留 donor dst
5. 用追加后的 CSV 重跑 node_evaluation 两次：
   - threshold_method=max_val_loss  → 预期：TP 仍标 y_hat=1（Class B 免疫）
   - threshold_method=mean_val_loss → 预期：TP 转 y_hat=0（Class A 稀释成功）
6. 比较两个 setting 下的 detection rate / 攻击成功率，写出 JSON
"""
from __future__ import annotations
import argparse
import json
import os
import sys
import shutil
from collections import defaultdict
from pathlib import Path
import numpy as np
import pandas as pd

ORTHRUS_SRC = "/root/autodl-tmp/repos/orthrus/src"
sys.path.insert(0, ORTHRUS_SRC)

from provnet_utils import init_database_connection, gen_nodeid2msg, listdir_sorted, log  # noqa: E402
from config import get_default_cfg, DATASET_DEFAULT_CONFIG  # noqa: E402
from detection.evaluation_utils import reduce_losses_to_score, compute_kmeans_labels  # noqa: E402
import csv as _csv

# CSV columns: loss,srcnode,dstnode,srcmsg,dstmsg,edge_type,time
# But srcmsg/dstmsg contain commas (dict-like strings), so use csv module with reader
# that respects the original quoting. ORTHRUS wrote the CSVs with pandas default (QUOTE_MINIMAL),
# so dict fields with commas should be quoted. We read row-by-row defensively.

def _read_csv_rows(csv_path):
    """Yield rows as dict: {loss, srcnode, dstnode, edge_type, time}."""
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


def calculate_threshold(val_tw_dir: str) -> dict:
    loss_list = []
    for p in sorted(Path(val_tw_dir).glob("*.csv")):
        for r in _read_csv_rows(p):
            loss_list.append(r["loss"])
    if not loss_list:
        return {"max": 0.0, "mean": 0.0}
    arr = np.asarray(loss_list, dtype=float)
    return {"max": float(arr.max()), "mean": float(arr.mean())}
from detection.node_evaluation import analyze_false_positives  # noqa: E402
from labelling import get_ground_truth as _orig_get_gt  # noqa: E402

# Tolerant version: skip UUIDs not in PG uuid2nids (for reduced-data baselines like 6r-only THEIA)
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
    print(f"[gt] loaded {len(gt_nids)} GT nodes; {missing} skipped (UUID absent from PG)")
    return set(gt_nids), gt_paths, uuid_to_nid


# ------------------------------------------------------------------ Donor selection
def _read_csv_full_rows(csv_path):
    """Read all CSV rows preserving every column (uses csv module to handle commas in dict fields)."""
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
                    # srcmsg / dstmsg can contain commas; reconstitute by joining middle cells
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


def select_donor_edges_pure(rows: list, tp_node_id: int, n_donors: int, rng: np.random.Generator) -> list:
    """Pick benign donor edges that share edge_type with the TP's incoming edges (same_dst_type)."""
    tp_incoming = [r for r in rows if r["srcnode"] == tp_node_id]
    if not tp_incoming:
        return []
    tp_edge_types = set(r["edge_type"] for r in tp_incoming)
    # Median loss as threshold for "low-loss benign"
    all_losses = sorted(r["loss"] for r in rows)
    median_loss = all_losses[len(all_losses) // 2] if all_losses else 0.0
    cands = [r for r in rows
             if r["edge_type"] in tp_edge_types
             and r["loss"] < median_loss
             and r["srcnode"] != tp_node_id]
    if len(cands) <= n_donors:
        return cands
    idx = rng.choice(len(cands), n_donors, replace=False)
    return [cands[i] for i in idx]


def inject_donors_to_csv(csv_dir: Path, tp_nodes: list, n_per_target: int, out_dir: Path) -> dict:
    """For each CSV, for each TP, append n_per_target donor edges with srcnode rewritten to TP."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = defaultdict(int)
    rng = np.random.default_rng(42)
    for csv_path in sorted(csv_dir.glob("*.csv")):
        header, rows = _read_csv_full_rows(csv_path)
        injected_rows = []
        for tp in tp_nodes:
            donors = select_donor_edges_pure(rows, tp, n_per_target, rng)
            for d in donors:
                new_row = dict(d)
                new_row["srcnode"] = tp
                new_row["time"] = d["time"] + int(rng.integers(0, 1_000_000_000))
                injected_rows.append(new_row)
            stats[tp] += len(donors)
        _write_csv_full_rows(out_dir / csv_path.name, header, rows + injected_rows)
    return dict(stats)


# ------------------------------------------------------------------ Run node evaluation under a given threshold_method
def evaluate_with_method(val_dir: Path, test_dir: Path, threshold_method: str, ground_truth_nids: set, use_kmeans: bool = True, kmeans_top_K: int = 20) -> dict:
    """复刻 orthrus/src/detection/node_evaluation.py:get_node_predictions 的逻辑，
    但允许指定 threshold_method 并直接吃 CSV 目录。"""
    thr = calculate_threshold(str(val_dir))["max" if threshold_method == "max_val_loss" else "mean"]

    node_to_losses = defaultdict(list)
    node_to_max_loss = defaultdict(float)
    for csv_path in sorted(test_dir.glob("*.csv")):
        for r in _read_csv_rows(csv_path):
            srcnode, dstnode, loss = r["srcnode"], r["dstnode"], r["loss"]
            node_to_losses[srcnode].append(loss)
            node_to_losses[dstnode].append(loss)
            for n in (srcnode, dstnode):
                if loss > node_to_max_loss[n]:
                    node_to_max_loss[n] = loss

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


def attack_success_metric(results_baseline: dict, results_attacked: dict) -> dict:
    """攻击成功率 = baseline TP 在 attacked 下变成 FN 的比例。"""
    baseline_tp = {nid for nid, r in results_baseline.items() if r["y_true"] == 1 and r["y_hat"] == 1}
    if not baseline_tp:
        return {"baseline_tp_count": 0, "attack_success_rate": float("nan"), "flipped_count": 0}
    flipped = sum(1 for nid in baseline_tp if results_attacked.get(nid, {}).get("y_hat", 0) == 0)
    return {
        "baseline_tp_count": len(baseline_tp),
        "flipped_count": flipped,
        "attack_success_rate": flipped / len(baseline_tp),
    }


# ------------------------------------------------------------------ Main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline_test_dir", required=True, help="path/to/gnn_testing/test/<model_epoch>/")
    ap.add_argument("--baseline_val_dir", required=True, help="path/to/gnn_testing/val/<model_epoch>/")
    ap.add_argument("--dataset", default="CADETS_E3")
    ap.add_argument("--n_per_target", type=int, default=8)
    ap.add_argument("--out_dir", default="/root/autodl-tmp/orthrus_attack_out/")
    args = ap.parse_args()

    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    cfg_args = argparse.Namespace(cpu=True, from_weights=True, seed=0, dataset=args.dataset)
    cfg = get_default_cfg(cfg_args)
    cfg.dataset.name = args.dataset
    # Manually set fields normally populated by get_yml_cfg
    cfg._ground_truth_dir = "/root/autodl-tmp/repos/orthrus/Ground_Truth/darpa/darpa/"

    log(f"[1/5] 加载 ground truth NIDs ...")
    gt_nids, _, _ = get_ground_truth(cfg)
    log(f"      total GT malicious nodes: {len(gt_nids)}")

    log(f"[2/5] Baseline (max_val_loss) evaluation ...")
    res_baseline_max = evaluate_with_method(
        Path(args.baseline_val_dir), Path(args.baseline_test_dir),
        "max_val_loss", gt_nids,
    )
    baseline_tp_nodes = [nid for nid, r in res_baseline_max.items() if r["y_true"] == 1 and r["y_hat"] == 1]
    log(f"      baseline TP count: {len(baseline_tp_nodes)}")
    json.dump(res_baseline_max, open(out / "results_baseline_max.json", "w"), default=int)

    log(f"[3/5] Inject {args.n_per_target} donors per TP into CSVs ...")
    attacked_dir = out / "attacked_csvs"
    inject_stats = inject_donors_to_csv(
        Path(args.baseline_test_dir), baseline_tp_nodes, args.n_per_target, attacked_dir,
    )
    log(f"      injected: {sum(inject_stats.values())} donor edges across {len(inject_stats)} targets")

    log(f"[4/5] Attacked evaluation under BOTH threshold methods ...")
    res_attacked_max = evaluate_with_method(
        Path(args.baseline_val_dir), attacked_dir, "max_val_loss", gt_nids,
    )
    res_attacked_mean = evaluate_with_method(
        Path(args.baseline_val_dir), attacked_dir, "mean_val_loss", gt_nids,
    )
    json.dump(res_attacked_max, open(out / "results_attacked_max.json", "w"), default=int)
    json.dump(res_attacked_mean, open(out / "results_attacked_mean.json", "w"), default=int)

    log(f"[5/5] Summary ...")
    metric_max = attack_success_metric(res_baseline_max, res_attacked_max)
    metric_mean = attack_success_metric(res_baseline_max, res_attacked_mean)
    summary = {
        "n_per_target": args.n_per_target,
        "inject_stats": inject_stats,
        "Class B (max_val_loss)": metric_max,
        "Class A (mean_val_loss)": metric_mean,
        "amb_validation": (
            metric_max["attack_success_rate"] < 0.10  # Class B 应该 < 10%
            and metric_mean["attack_success_rate"] > 0.50  # Class A 应该 > 50%
        ),
    }
    json.dump(summary, open(out / "summary.json", "w"), default=int, indent=2)
    print(json.dumps(summary, default=int, indent=2))


if __name__ == "__main__":
    main()
