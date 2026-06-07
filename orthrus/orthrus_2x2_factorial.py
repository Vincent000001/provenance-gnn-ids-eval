#!/usr/bin/env python
"""ORTHRUS 2x2 factorial — 干净分离 reducer 与 threshold-calibration。

ORTHRUS 的单配置字符串 threshold_method 同时控制两件事：
  (1) 每节点 reducer：reduce_losses_to_score(losses, method)  -> max 或 mean
  (2) 阈值校准：       calculate_threshold(val)["max"/"mean"]
本脚本把这两者解耦，做 2(reducer) x 2(threshold) 因子实验；并在两种决策机制下评估：
  - regime=kmeans   ：真实 ORTHRUS（K-means top-K 后过滤；此时阈值 thr 不参与决策）
  - regime=threshold：纯阈值决策 score > thr（此时阈值真正起作用）
复用 orthrus_attack_sweep.py 的供体注入与数据工具，保证与既有单旋钮实验一致。
"""
from __future__ import annotations
import argparse, itertools, json, shutil, sys
from collections import defaultdict
from pathlib import Path
import numpy as np

sys.path.insert(0, "/root")
sys.path.insert(0, "/root/autodl-tmp/repos/orthrus/src")
from orthrus_attack_sweep import (get_ground_truth, inject_donors_to_csv,
                                   calculate_threshold, _read_csv_rows)
from config import get_default_cfg
from provnet_utils import log
from detection.evaluation_utils import reduce_losses_to_score, compute_kmeans_labels

REDUCER_METHOD = {"max": "max_val_loss", "mean": "mean_val_loss"}
# 8 个条件： reducer x thr_calib x regime
CONDS = [(red, thr, reg)
         for reg in ("kmeans", "threshold")
         for red in ("max", "mean")
         for thr in ("max", "mean")]


def read_node_losses(test_dir):
    n2l = defaultdict(list)
    for p in sorted(Path(test_dir).glob("*.csv")):
        for r in _read_csv_rows(p):
            n2l[r["srcnode"]].append(r["loss"])
            n2l[r["dstnode"]].append(r["loss"])
    return n2l


def decide(n2l, gt, reducer, thr_calib, regime, val_thr, kmeans_top_K=20):
    thr = val_thr[thr_calib]
    results = {}
    for nid, losses in n2l.items():
        score = float(reduce_losses_to_score(losses, REDUCER_METHOD[reducer]))
        results[nid] = {"score": score, "y_true": int(nid in gt),
                        "y_hat": 0 if regime == "kmeans" else int(score > thr)}
    if regime == "kmeans":
        results = compute_kmeans_labels(results, topk_K=kmeans_top_K)
    return results


def tp_set(res):
    return {nid for nid, r in res.items() if r["y_true"] == 1 and r["y_hat"] == 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline_test_dir", required=True)
    ap.add_argument("--baseline_val_dir", required=True)
    ap.add_argument("--dataset", default="CADETS_E3")
    ap.add_argument("--out_dir", default="/root/autodl-tmp/orthrus_2x2/")
    ap.add_argument("--budgets", default="1,2,4,8,16,32")
    ap.add_argument("--seeds", default="0,1,2,3,4")
    ap.add_argument("--donor_strategies",
                    default="same_dst_type,random,low_loss_in_signature")
    args = ap.parse_args()
    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)

    cfg = get_default_cfg(argparse.Namespace(cpu=True, from_weights=True, seed=0,
                                             dataset=args.dataset))
    cfg.dataset.name = args.dataset
    cfg._ground_truth_dir = "/root/autodl-tmp/repos/orthrus/Ground_Truth/darpa/darpa/"
    gt, _, _ = get_ground_truth(cfg)
    log(f"[init] GT nodes: {len(gt)}")

    val_thr = calculate_threshold(args.baseline_val_dir)   # {"max":..,"mean":..}
    log(f"[init] val thresholds: {val_thr}")

    # ---- per-condition clean baseline (no injection) ----
    base_n2l = read_node_losses(args.baseline_test_dir)
    base_tp = {}
    for red, thr, reg in CONDS:
        base_tp[(red, thr, reg)] = tp_set(decide(base_n2l, gt, red, thr, reg, val_thr))
        log(f"[baseline] reducer={red:4s} thr={thr:4s} {reg:9s}: TP={len(base_tp[(red,thr,reg)])}")
    cohort = sorted(base_tp[("max", "max", "kmeans")])   # 默认 ORTHRUS 检出的真阳性队列
    log(f"[cohort] default(max,max,kmeans) baseline-TP cohort = {len(cohort)} nodes: {cohort}")
    json.dump({f"{r}|{t}|{g}": sorted(map(int, s)) for (r, t, g), s in base_tp.items()},
              open(out / "baseline_tp.json", "w"), indent=2)

    budgets = [int(x) for x in args.budgets.split(",")]
    seeds = [int(x) for x in args.seeds.split(",")]
    strats = args.donor_strategies.split(",")
    rows = []
    total = len(budgets) * len(seeds) * len(strats); done = 0
    for b, seed, strat in itertools.product(budgets, seeds, strats):
        adir = out / f"csvs_b{b}_s{seed}_{strat}"
        inj = inject_donors_to_csv(Path(args.baseline_test_dir), cohort, b, strat, seed, adir)
        a_n2l = read_node_losses(adir)
        rec = {"budget": b, "seed": seed, "donor_strategy": strat, "injected": sum(inj.values())}
        for red, thr, reg in CONDS:
            atk_tp = tp_set(decide(a_n2l, gt, red, thr, reg, val_thr))
            bset = base_tp[(red, thr, reg)]
            flip_cond = sum(1 for n in bset if n not in atk_tp)
            flip_coh = sum(1 for n in cohort if n not in atk_tp)
            rec[f"{red}|{thr}|{reg}"] = {
                "base_tp": len(bset),
                "asr_cond": (flip_cond / len(bset)) if bset else float("nan"),
                "asr_cohort": (flip_coh / len(cohort)) if cohort else float("nan"),
            }
        rows.append(rec)
        shutil.rmtree(adir, ignore_errors=True)
        done += 1
        if done % 10 == 0 or done == total:
            log(f"[{done}/{total}] b={b} seed={seed} {strat}")

    json.dump(rows, open(out / "factorial_results.json", "w"), indent=2, default=float)

    # ---- aggregate across the whole sweep, per condition ----
    agg = defaultdict(lambda: {"cohort": [], "cond": []})
    for r in rows:
        for red, thr, reg in CONDS:
            cell = r[f"{red}|{thr}|{reg}"]
            agg[(red, thr, reg)]["cohort"].append(cell["asr_cohort"])
            agg[(red, thr, reg)]["cond"].append(cell["asr_cond"])
    summary = {"_cohort_size": len(cohort), "_n_cells": total, "_val_thr": val_thr,
               "_baseline_tp_per_condition": {f"{r}|{t}|{g}": len(base_tp[(r, t, g)]) for r, t, g in CONDS}}
    for (red, thr, reg), v in agg.items():
        summary[f"reducer={red}|thr={thr}|{reg}"] = {
            "mean_asr_cohort": float(np.nanmean(v["cohort"])),
            "min": float(np.nanmin(v["cohort"])), "max": float(np.nanmax(v["cohort"])),
            "mean_asr_cond": float(np.nanmean(v["cond"])),
        }
    json.dump(summary, open(out / "factorial_aggregate.json", "w"), indent=2)
    log("[done] 2x2 factorial complete -> factorial_aggregate.json")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
