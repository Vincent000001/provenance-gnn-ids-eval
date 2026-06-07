#!/usr/bin/env python
# MAGIC benign-dilution 攻击 harness —— 加 --donor {same_dst_type,random}。
# same_dst_type 分支与原 magic_attack.py 逐字一致（matched 行可复现）；random=任意良性源 in-edge（负对照）。
# cohort/threshold/模型/KNN 全部与原版相同（确定性），保证 Table 2 两行来自同一条件。
import os, json, argparse, pickle as pkl, time, random
import numpy as np
import torch
import dgl
from sklearn.neighbors import NearestNeighbors
from sklearn.metrics import precision_recall_curve
from utils.loaddata import load_metadata, load_entity_level_dataset
from model.autoencoder import build_model
from utils.config import build_args
from utils.utils import set_random_seed

def embed_full(model, g, device):
    with torch.no_grad():
        return model.embed(g.to(device)).cpu().numpy()

def embed_target_subgraph(model, g, target, k, device):
    sg, inv = dgl.khop_in_subgraph(g, target, k=k, store_ids=True)
    with torch.no_grad():
        rep = model.embed(sg.to(device)).cpu().numpy()
    nid = sg.ndata[dgl.NID].cpu().numpy()
    pos = int(np.where(nid==target)[0][0])
    return rep[pos]

def inject_benign_in_edges(g, target, budget, benign_mask, ntype, etype, donor, rng):
    tgt_type = int(ntype[target])
    src_all, dst_all = g.edges()
    src_all=src_all.numpy(); dst_all=dst_all.numpy()
    dst_type = ntype[dst_all]
    if donor=='random':
        # 负对照：任意良性源的真实 in-edge（不按目标类型匹配）
        cand = np.where(benign_mask[src_all])[0]
    else:
        # same-dst-type：dst 类型==target 类型 且 src benign（与原版逐字一致）
        cand = np.where((dst_type==tgt_type) & benign_mask[src_all])[0]
    if len(cand)==0:
        return g, 0
    pick = rng.choice(cand, size=min(budget,len(cand)), replace=(len(cand)<budget))
    new_src = src_all[pick]; new_et = etype[pick]
    g2 = g.clone()
    g2 = dgl.add_edges(g2, torch.tensor(new_src,dtype=torch.long),
                       torch.tensor([target]*len(new_src),dtype=torch.long),
                       data={'type':torch.tensor(new_et,dtype=g.edata['type'].dtype)})
    edim = g.edata['attr'].shape[1]
    new_attr = torch.nn.functional.one_hot(torch.tensor(new_et,dtype=torch.long).view(-1),num_classes=edim).float()
    g2.edata['attr'][-len(new_src):] = new_attr
    return g2, len(new_src)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--dataset',default='cadets')
    ap.add_argument('--cohort',default='leaf',choices=['leaf','nonleaf'])
    ap.add_argument('--budgets',default='0,1,2,4,8')
    ap.add_argument('--seeds',default='0,1,2,3,4')
    ap.add_argument('--embed-mode',default='full',choices=['subgraph','full'])
    ap.add_argument('--max-targets',type=int,default=100)
    ap.add_argument('--device',type=int,default=0)
    ap.add_argument('--donor',default='random',choices=['same_dst_type','random'])
    ap.add_argument('--tag',default='')
    a,_=ap.parse_known_args()
    ds=a.dataset
    budgets=[int(x) for x in a.budgets.split(',')]
    seeds=[int(x) for x in a.seeds.split(',')]
    device=torch.device('cpu' if a.device<0 else f'cuda:{a.device}')
    import sys as _sys; _argv=_sys.argv; _sys.argv=['magic','--dataset',ds,'--device',str(a.device)]
    args=build_args(); _sys.argv=_argv
    args.dataset=ds; args.num_hidden=64; args.num_layers=3
    set_random_seed(0)
    meta=load_metadata(ds); args.n_dim=meta['node_feature_dim']; args.e_dim=meta['edge_feature_dim']
    model=build_model(args); model.load_state_dict(torch.load(f'./checkpoints/checkpoint-{ds}.pt',map_location='cpu'))
    model=model.to(device); model.eval()
    K=3
    malicious=meta['malicious'][0] if isinstance(meta['malicious'],(list,tuple)) else meta['malicious']
    n_train=meta['n_train']; n_test=meta['n_test']
    t0=time.time()
    xtr=[]
    for i in range(n_train):
        xtr.append(embed_full(model, load_entity_level_dataset(ds,'train',i), device))
    xtr=np.concatenate(xtr,0)
    mu=xtr.mean(0); sd=xtr.std(0)
    xtr_n=(xtr-mu)/sd
    nneigh=200 if ds=='cadets' else 10
    nbrs=NearestNeighbors(n_neighbors=nneigh,n_jobs=-1).fit(xtr_n)
    with open(f'./eval_result/distance_save_{ds}.pkl','rb') as f:
        mean_distance,_=pkl.load(f)
    print(f'[t={time.time()-t0:.0f}s] train embed+KNN ready, mean_distance={mean_distance:.4f}', flush=True)
    gt=load_entity_level_dataset(ds,'test',n_test-1)
    ntype=gt.ndata['type'].numpy().reshape(-1)
    etype=gt.edata['type'].numpy().reshape(-1)
    n_nodes=gt.num_nodes()
    benign_mask=np.ones(n_nodes,dtype=bool)
    for m in malicious:
        if m<n_nodes: benign_mask[m]=False
    x_test_clean=embed_full(model,gt,device)
    xt_n=(x_test_clean-mu)/sd
    d_te,_=nbrs.kneighbors(xt_n,n_neighbors=nneigh)
    score_clean=d_te.mean(1)/mean_distance
    y=np.zeros(n_nodes)
    for m in malicious:
        if m<n_nodes: y[m]=1.0
    prec,rec,thr=precision_recall_curve(y,score_clean); f1=2*prec*rec/(rec+prec+1e-9)
    threshold=float(thr[int(np.argmax(f1))])
    indeg=gt.in_degrees().numpy(); outdeg=gt.out_degrees().numpy()
    mal=np.array([m for m in malicious if m<n_nodes])
    detected=mal[score_clean[mal]>=threshold]
    if a.cohort=='leaf':
        cohort=[int(m) for m in detected if indeg[m]>=1 and outdeg[m]==0]
    else:
        cohort=[int(m) for m in detected if not(indeg[m]>=1 and outdeg[m]==0)]
    cohort=sorted(cohort,key=lambda m:-score_clean[m])[:a.max_targets]
    print(f'[t={time.time()-t0:.0f}s] donor={a.donor} threshold={threshold:.4f} cohort({a.cohort})={len(cohort)}',flush=True)
    def target_score_after(g2,t):
        if a.embed_mode=='subgraph':
            e=embed_target_subgraph(model,g2,t,K,device)
        else:
            e=embed_full(model,g2,device)[t]
        en=(e-mu)/sd
        d,_=nbrs.kneighbors(en.reshape(1,-1),n_neighbors=nneigh)
        return float(d.mean()/mean_distance)
    results={'dataset':ds,'cohort':a.cohort,'donor':a.donor,'threshold':threshold,'n_targets':len(cohort),
             'embed_mode':a.embed_mode,'budgets':budgets,'seeds':seeds,'per_budget':{}}
    for b in budgets:
        frac_per_seed=[]
        for s in seeds:
            rng=np.random.default_rng(s); set_random_seed(s)
            below=0
            for t in cohort:
                if b==0:
                    sc=float(score_clean[t])
                else:
                    g2,added=inject_benign_in_edges(gt,t,b,benign_mask,ntype,etype,a.donor,rng)
                    sc=target_score_after(g2,t)
                if sc<threshold: below+=1
            frac_per_seed.append(below/max(len(cohort),1))
        results['per_budget'][b]={'mean':float(np.mean(frac_per_seed)),
                                  'min':float(np.min(frac_per_seed)),
                                  'max':float(np.max(frac_per_seed)),
                                  'per_seed':frac_per_seed}
        print(f'[t={time.time()-t0:.0f}s] donor={a.donor} budget={b} below-thr frac mean={np.mean(frac_per_seed):.4f} {frac_per_seed}',flush=True)
    os.makedirs('/root/attack_out',exist_ok=True)
    outp=f'/root/attack_out/attack_{ds}_{a.cohort}_{a.donor}_{a.embed_mode}{a.tag}.json'
    with open(outp,'w') as f: json.dump(results,f,indent=2)
    print('SAVED',outp,flush=True)

if __name__=='__main__': main()
