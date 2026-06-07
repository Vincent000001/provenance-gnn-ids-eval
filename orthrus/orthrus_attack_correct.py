#!/usr/bin/env python
"""修正版 ORTHRUS A 类稀释攻击：攻击"检测器真正检出的恶意节点"。
决策=阈值(score>thr)，即归约器分数直接决定判定的机制。
cohort = (max,thr) 与 (mean,thr) 各自基线检出的 GT。
对 reducer∈{max(B), mean(A)}：测逃逸率(被检出节点被压到阈值下) vs 预算，并记录真实注入边数(隐蔽性)。"""
import sys, json, itertools, shutil, argparse
from collections import defaultdict
from pathlib import Path
import numpy as np
sys.path.insert(0,"/root"); sys.path.insert(0,"/root/autodl-tmp/repos/orthrus/src")
from orthrus_attack_sweep import get_ground_truth, inject_donors_to_csv, calculate_threshold, _read_csv_rows
from config import get_default_cfg
from provnet_utils import log
from detection.evaluation_utils import reduce_losses_to_score
REDM={"max":"max_val_loss","mean":"mean_val_loss"}
def read_n2l(d):
    n2l=defaultdict(list)
    for p in sorted(Path(d).glob("*.csv")):
        for r in _read_csv_rows(p):
            n2l[r["srcnode"]].append(r["loss"]); n2l[r["dstnode"]].append(r["loss"])
    return n2l
def detected_gt(n2l,gt,red,thr):
    return {n for n,L in n2l.items() if n in gt and reduce_losses_to_score(L,REDM[red])>thr[red]}
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--test_dir",required=True); ap.add_argument("--val_dir",required=True)
    ap.add_argument("--dataset",default="CADETS_E3"); ap.add_argument("--out_dir",default="/root/autodl-tmp/orthrus_attack_correct/")
    ap.add_argument("--budgets",default="1,2,4,8,16,32"); ap.add_argument("--seeds",default="0,1,2,3,4")
    ap.add_argument("--strategies",default="same_dst_type,random,low_loss_in_signature")
    ap.add_argument("--database",default=None)
    ap.add_argument("--gt_json",default=None)  # 从缓存 baseline(含 y_true) 取 GT，绕过 DB
    a=ap.parse_args(); out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    if a.gt_json:
        bj=json.load(open(a.gt_json)); gt={int(n) for n,v in bj.items() if v.get("y_true")==1}
        log(f"GT from json: {len(gt)}")
    else:
        cfg=get_default_cfg(argparse.Namespace(cpu=True,from_weights=True,seed=0,dataset=a.dataset))
        cfg.dataset.name=a.dataset; cfg._ground_truth_dir="/root/autodl-tmp/repos/orthrus/Ground_Truth/darpa/darpa/"
        if a.database:
            cfg.dataset.database=a.database; cfg.dataset.database_all_file=a.database
        gt,_,_=get_ground_truth(cfg)
    thr=calculate_threshold(a.val_dir); log(f"thr={thr}")
    base=read_n2l(a.test_dir)
    cmax=detected_gt(base,gt,"max",thr); cmean=detected_gt(base,gt,"mean",thr); cohort=sorted(cmax|cmean)
    log(f"baseline-detected GT: max(B)={len(cmax)} mean(A)={len(cmean)} union={len(cohort)}")
    B=[int(x) for x in a.budgets.split(",")]; S=[int(x) for x in a.seeds.split(",")]; ST=a.strategies.split(",")
    rows=[]; tot=len(B)*len(S)*len(ST); done=0
    for b,s,st in itertools.product(B,S,ST):
        adir=out/f"c_b{b}_s{s}_{st}"; inj=inject_donors_to_csv(Path(a.test_dir),cohort,b,st,s,adir); an=read_n2l(adir)
        injc=[inj.get(n,0) for n in cohort]; injectable=sum(1 for x in injc if x>0)
        rec={"budget":b,"seed":s,"strategy":st,
             "inj_edges_per_node":{"mean":float(np.mean(injc)),"median":float(np.median(injc)),"max":int(max(injc))},
             "injectable_nodes":f"{injectable}/{len(cohort)}"}
        for red,coh in [("max",cmax),("mean",cmean)]:
            ev=sum(1 for n in coh if reduce_losses_to_score(an[n],REDM[red])<=thr[red])
            rec[f"{red}_evasion"]={"cohort":len(coh),"evaded":ev,"rate":(ev/len(coh) if coh else float("nan"))}
        rows.append(rec); shutil.rmtree(adir,ignore_errors=True); done+=1
        if done%10==0 or done==tot: log(f"[{done}/{tot}]")
    json.dump(rows,open(out/"results.json","w"),indent=2,default=float)
    agg={"_cohort_max_B":len(cmax),"_cohort_mean_A":len(cmean),"_thr":thr}
    for red,lab in [("mean","A"),("max","B")]:
        for b in B:
            v=[r[f"{red}_evasion"]["rate"] for r in rows if r["budget"]==b]
            ic=[r["inj_edges_per_node"]["median"] for r in rows if r["budget"]==b]
            agg[f"{lab}({red})_b{b}"]={"evasion_mean":float(np.nanmean(v)),"evasion_min":float(np.nanmin(v)),
                "evasion_max":float(np.nanmax(v)),"median_inj_edges_per_node":float(np.median(ic))}
    json.dump(agg,open(out/"aggregate.json","w"),indent=2)
    log("[done]"); print(json.dumps(agg,indent=2,ensure_ascii=False))
if __name__=="__main__": main()
