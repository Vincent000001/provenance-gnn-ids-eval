#!/usr/bin/env python
"""ORTHRUS A 类攻击 — 供体不偷看分数（合规威胁模型）。
供体只用：边类型签名匹配（架构知识）+ 源节点为良性(非GT) + 时间抖动；不使用每边 loss。
其余同修正版：cohort=各归约器自己检出的 GT、阈值决策、逃逸率 vs 预算。"""
import sys, json, itertools, shutil, argparse
from collections import defaultdict
from pathlib import Path
import numpy as np
sys.path.insert(0, "/root"); sys.path.insert(0, "/root/autodl-tmp/repos/orthrus/src")
from orthrus_attack_sweep import (get_ground_truth, calculate_threshold, _read_csv_rows,
                                   _read_csv_full_rows, _write_csv_full_rows)
from config import get_default_cfg
from provnet_utils import log
from detection.evaluation_utils import reduce_losses_to_score
REDM = {"max": "max_val_loss", "mean": "mean_val_loss"}

def read_n2l(d):
    n2l = defaultdict(list)
    for p in sorted(Path(d).glob("*.csv")):
        for r in _read_csv_rows(p):
            n2l[r["srcnode"]].append(r["loss"]); n2l[r["dstnode"]].append(r["loss"])
    return n2l

def detected_gt(n2l, gt, red, thr):
    return {n for n, L in n2l.items() if n in gt and reduce_losses_to_score(L, REDM[red]) > thr[red]}

def inject_scorefree(test_dir, cohort, b, gtset, seed, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed); stats = defaultdict(int)
    for csv_path in sorted(Path(test_dir).glob("*.csv")):
        header, rows = _read_csv_full_rows(csv_path)
        injected = []
        for tp in cohort:
            tp_in = [r for r in rows if r["srcnode"] == tp]
            if not tp_in: continue
            tp_types = set(r["edge_type"] for r in tp_in)
            # 候选：边类型签名匹配 + 源良性(非GT) + 源≠tp —— 不用 loss
            cand = [r for r in rows if r["edge_type"] in tp_types and r["srcnode"] not in gtset and r["srcnode"] != tp]
            if not cand: continue
            idx = rng.choice(len(cand), min(b, len(cand)), replace=(len(cand) < b))
            for i in idx:
                d = dict(cand[i]); d["srcnode"] = tp; d["time"] = d["time"] + int(rng.integers(0, 10**9))
                injected.append(d); stats[tp] += 1
        _write_csv_full_rows(out_dir / csv_path.name, header, rows + injected)
    return dict(stats)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test_dir", required=True); ap.add_argument("--val_dir", required=True)
    ap.add_argument("--dataset", default="CADETS_E3"); ap.add_argument("--out_dir", default="/root/autodl-tmp/orthrus_scorefree/")
    ap.add_argument("--budgets", default="1,2,4,8,16,32"); ap.add_argument("--seeds", default="0,1,2,3,4")
    a = ap.parse_args(); out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    cfg = get_default_cfg(argparse.Namespace(cpu=True, from_weights=True, seed=0, dataset=a.dataset))
    cfg.dataset.name = a.dataset; cfg._ground_truth_dir = "/root/autodl-tmp/repos/orthrus/Ground_Truth/darpa/darpa/"
    gt, _, _ = get_ground_truth(cfg); gtset = set(gt); thr = calculate_threshold(a.val_dir)
    log(f"thr={thr} GT={len(gt)}")
    base = read_n2l(a.test_dir)
    cmax = detected_gt(base, gt, "max", thr); cmean = detected_gt(base, gt, "mean", thr); cohort = sorted(cmax | cmean)
    log(f"detected GT: max(B)={len(cmax)} mean(A)={len(cmean)} union={len(cohort)}")
    B = [int(x) for x in a.budgets.split(",")]; S = [int(x) for x in a.seeds.split(",")]; rows = []; tot = len(B)*len(S); done = 0
    for b, s in itertools.product(B, S):
        adir = out / f"sf_b{b}_s{s}"; inj = inject_scorefree(a.test_dir, cohort, b, gtset, s, adir); an = read_n2l(adir)
        injc = [inj.get(n, 0) for n in cohort]
        rec = {"budget": b, "seed": s, "median_inj": float(np.median(injc)) if injc else 0, "max_inj": int(max(injc)) if injc else 0}
        for red, coh in [("max", cmax), ("mean", cmean)]:
            ev = sum(1 for n in coh if reduce_losses_to_score(an[n], REDM[red]) <= thr[red])
            rec[f"{red}_ev"] = {"cohort": len(coh), "evaded": ev, "rate": (ev/len(coh) if coh else float("nan"))}
        rows.append(rec); shutil.rmtree(adir, ignore_errors=True); done += 1
        if done % 6 == 0 or done == tot: log(f"[{done}/{tot}]")
    json.dump(rows, open(out/"results.json", "w"), indent=2, default=float)
    agg = {"_cmax_B": len(cmax), "_cmean_A": len(cmean), "_thr": thr}
    for red, lab in [("mean", "A"), ("max", "B")]:
        for b in B:
            v = [r[f"{red}_ev"]["rate"] for r in rows if r["budget"] == b]
            ic = [r["median_inj"] for r in rows if r["budget"] == b]
            agg[f"{lab}({red})_b{b}"] = {"evasion_mean": float(np.nanmean(v)), "min": float(np.nanmin(v)),
                                          "max": float(np.nanmax(v)), "median_inj": float(np.median(ic))}
    json.dump(agg, open(out/"aggregate.json", "w"), indent=2)
    log("[done]"); print(json.dumps(agg, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
