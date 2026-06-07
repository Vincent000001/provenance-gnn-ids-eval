#!/usr/bin/env python
# MAGIC benign-dilution 攻击 harness（论文主结果）。
# 协议：frozen checkpoint + 固定 clean threshold；向恶意目标注入 same-dst-type 的真实 benign in-edge；
# 重新 embed → 重算 KNN(200) 分数（与官方 entity eval 同口径）→ below-threshold fraction。
# 用法：python magic_attack.py --dataset cadets --cohort leaf --budgets 0,1,4,8 --seeds 0,1,2 \
#        --embed-mode subgraph --max-targets 23 [--device -1|0] [--validate]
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
    # eval 模式下 BatchNorm 用 running stats，k 层 GAT 的节点嵌入仅依赖其 k-hop in-邻域
    sg, inv = dgl.khop_in_subgraph(g, {0:0} if False else target, k=k, store_ids=True)
    # khop_in_subgraph 接受节点 id；返回子图与 target 在子图中的新 id（通过 NID 映射）
    with torch.no_grad():
        rep = model.embed(sg.to(device)).cpu().numpy()
    # 找 target 在子图中的行
    nid = sg.ndata[dgl.NID].cpu().numpy()
    pos = int(np.where(nid==target)[0][0])
    return rep[pos]

def benign_attention_mass(model, g, target, k, device, benign_mask):
    """量目标节点在第 1 层 GAT 上 benign-source in-edge 的归一化注意力占比。"""
    sg, _ = dgl.khop_in_subgraph(g, target, k=k, store_ids=True)
    sg = sg.to(device)
    with torch.no_grad():
        h0 = sg.ndata['attr']
        _, attn = model.encoder.gats[0](sg, h0, get_attention=True)  # [num_edges, n_heads, 1]
    attn = attn.mean(dim=1).squeeze(-1).cpu().numpy()  # 头平均 → [num_edges]
    nid_orig = sg.ndata[dgl.NID].cpu().numpy()
    tgt_in_sg = int(np.where(nid_orig==target)[0][0])
    src_sg, dst_sg = sg.edges()
    src_sg=src_sg.cpu().numpy(); dst_sg=dst_sg.cpu().numpy()
    in_mask = (dst_sg==tgt_in_sg)
    if in_mask.sum()==0: return float('nan'), 0
    in_eids = np.where(in_mask)[0]
    in_src_orig = nid_orig[src_sg[in_eids]]  # 原图节点 id
    in_src_benign = benign_mask[in_src_orig]
    total = float(attn[in_eids].sum())
    if total<=0: return float('nan'), int(in_mask.sum())
    benign_attn = float(attn[in_eids][in_src_benign].sum())
    return benign_attn/total, int(in_mask.sum())

def inject_benign_in_edges(g, target, budget, benign_mask, ntype, etype, n2type, rng, donor='same_dst_type', score_clean=None):
    # same_dst_type（机制正确）：选 dst 类型==target 类型、且 src 为 benign 的真实边，复制 (src->target)
    # random（负对照）：随机 benign 源 + 随机边类型，不做 dst-type 匹配
    tgt_type = int(ntype[target])
    src_all, dst_all = g.edges()
    src_all=src_all.numpy(); dst_all=dst_all.numpy()
    if donor=='random':
        benign_nodes=np.where(benign_mask)[0]
        new_src=rng.choice(benign_nodes,size=budget,replace=(len(benign_nodes)<budget))
        new_et=rng.choice(etype,size=budget,replace=True)
    elif donor in ('in_signature','low_score_in_signature'):
        # 匹配目标入边主导签名 (src_type, edge_type)，donor 为同签名的 benign 源
        in_eids=np.where(dst_all==target)[0]
        if len(in_eids)==0: return g,0
        pairs=np.stack([ntype[src_all[in_eids]], etype[in_eids]],axis=1)
        uniq,cnts=np.unique(pairs,axis=0,return_counts=True)
        sig_st,sig_et=uniq[int(np.argmax(cnts))]
        cand=np.where((ntype[dst_all]==tgt_type)&(etype==sig_et)&(ntype[src_all]==sig_st)&benign_mask[src_all])[0]
        if len(cand)==0:
            cand=np.where((ntype[dst_all]==tgt_type)&(etype==sig_et)&benign_mask[src_all])[0]
        if len(cand)==0: return g,0
        if donor=='low_score_in_signature' and score_clean is not None:
            # 按 src clean score 升序，取前 max(budget*4, 64) 作为低分池，再随机抽 budget
            src_scores=score_clean[src_all[cand]]
            order=np.argsort(src_scores)
            pool=cand[order[:max(budget*4,64)]]
            pick=rng.choice(pool,size=min(budget,len(pool)),replace=(len(pool)<budget))
        else:
            pick=rng.choice(cand,size=min(budget,len(cand)),replace=(len(cand)<budget))
        new_src=src_all[pick]; new_et=etype[pick]
    else:
        dst_type = ntype[dst_all]
        cand = np.where((dst_type==tgt_type) & benign_mask[src_all])[0]
        if len(cand)==0:
            return g, 0
        pick = rng.choice(cand, size=min(budget,len(cand)), replace=(len(cand)<budget))
        new_src = src_all[pick]; new_et = etype[pick]
    g2 = g.clone()
    g2 = dgl.add_edges(g2, torch.tensor(new_src,dtype=torch.long),
                       torch.tensor([target]*len(new_src),dtype=torch.long),
                       data={'type':torch.tensor(new_et,dtype=g.edata['type'].dtype)})
    # 补 edata['attr']（one-hot of type），与 transform_graph 一致
    edim = g.edata['attr'].shape[1]
    new_attr = torch.nn.functional.one_hot(torch.tensor(new_et,dtype=torch.long).view(-1),num_classes=edim).float()
    g2.edata['attr'][-len(new_src):] = new_attr
    return g2, len(new_src)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--dataset',default='cadets')
    ap.add_argument('--cohort',default='leaf',choices=['leaf','nonleaf'])
    ap.add_argument('--budgets',default='0,1,4,8')
    ap.add_argument('--seeds',default='0,1,2')
    ap.add_argument('--embed-mode',default='subgraph',choices=['subgraph','full'])
    ap.add_argument('--max-targets',type=int,default=23)
    ap.add_argument('--device',type=int,default=-1)
    ap.add_argument('--donor',default='same_dst_type',choices=['same_dst_type','random','in_signature','low_score_in_signature'])
    ap.add_argument('--validate',action='store_true')
    ap.add_argument('--measure-attention',action='store_true',help='钩第一层 GAT attention，量 benign-source attention mass')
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
    K=3  # num_layers
    malicious=meta['malicious'][0] if isinstance(meta['malicious'],(list,tuple)) else meta['malicious']
    n_train=meta['n_train']; n_test=meta['n_test']
    t0=time.time()
    # 1) 训练嵌入 + KNN(200)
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
    # 2) 测试图 + 干净分数 + 阈值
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
    y=np.zeros(n_nodes);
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
    # ② candidate-filtration funnel：透明披露 cohort 选择过程
    full_cohort_size=len(cohort)
    cohort=sorted(cohort,key=lambda m:-score_clean[m])[:a.max_targets]
    funnel={
        'n_malicious_total':int(len(malicious)),
        'n_malicious_in_test':int(len(mal)),
        'n_clean_detected':int(len(detected)),
        'n_leaf_detected':int(sum(1 for m in detected if indeg[m]>=1 and outdeg[m]==0)),
        'n_nonleaf_detected':int(sum(1 for m in detected if not(indeg[m]>=1 and outdeg[m]==0))),
        'n_cohort_full':full_cohort_size,
        'n_cohort_selected':len(cohort),
        'selection_rule':f'sort by clean score desc, top {a.max_targets}'
    }
    print(f'[t={time.time()-t0:.0f}s] threshold={threshold:.4f} cohort({a.cohort})={len(cohort)} | funnel: {funnel}',flush=True)
    # 3) 可选：校验 subgraph≡full
    if a.validate and len(cohort)>0:
        diffs=[]
        for t in cohort[:5]:
            e_sub=embed_target_subgraph(model,gt,t,K,device)
            diffs.append(float(np.abs(e_sub-x_test_clean[t]).max()))
        print(f'[validate] subgraph vs full max|Δ| on 5 targets: {max(diffs):.2e}',flush=True)
    # 4) 攻击 sweep
    def target_score_after(g2,t):
        if a.embed_mode=='subgraph':
            e=embed_target_subgraph(model,g2,t,K,device)
        else:
            e=embed_full(model,g2,device)[t]
        en=(e-mu)/sd
        d,_=nbrs.kneighbors(en.reshape(1,-1),n_neighbors=nneigh)
        return float(d.mean()/mean_distance)
    results={'dataset':ds,'cohort':a.cohort,'threshold':threshold,'n_targets':len(cohort),
             'embed_mode':a.embed_mode,'budgets':budgets,'seeds':seeds,'per_budget':{}}
    for b in budgets:
        frac_per_seed=[]; attn_per_seed=[]
        for s in seeds:
            rng=np.random.default_rng(s); set_random_seed(s)
            below=0; attn_masses=[]
            for t in cohort:
                if b==0:
                    sc=float(score_clean[t])
                    if a.measure_attention:
                        am,_=benign_attention_mass(model,gt,t,K,device,benign_mask)
                        attn_masses.append(am)
                else:
                    g2,added=inject_benign_in_edges(gt,t,b,benign_mask,ntype,etype,None,rng,donor=a.donor,score_clean=score_clean)
                    sc=target_score_after(g2,t)
                    if a.measure_attention:
                        am,_=benign_attention_mass(model,g2,t,K,device,benign_mask)
                        attn_masses.append(am)
                if sc<threshold: below+=1
            frac_per_seed.append(below/max(len(cohort),1))
            if attn_masses:
                am_clean=[x for x in attn_masses if x==x]  # 过滤 nan
                attn_per_seed.append(float(np.mean(am_clean)) if am_clean else float('nan'))
        results['per_budget'][b]={'mean':float(np.mean(frac_per_seed)),
                                  'min':float(np.min(frac_per_seed)),
                                  'max':float(np.max(frac_per_seed)),
                                  'per_seed':frac_per_seed}
        if attn_per_seed:
            results['per_budget'][b]['benign_attn_mass_mean']=float(np.nanmean(attn_per_seed))
            print(f'[t={time.time()-t0:.0f}s] budget={b} below-thr={np.mean(frac_per_seed):.4f} benign_attn_mass={np.nanmean(attn_per_seed):.4f} {frac_per_seed}',flush=True)
        else:
            print(f'[t={time.time()-t0:.0f}s] budget={b} below-thr frac mean={np.mean(frac_per_seed):.4f} {frac_per_seed}',flush=True)
    os.makedirs('/root/attack_out',exist_ok=True)
    results['donor']=a.donor
    results['funnel']=funnel
    outp=f'/root/attack_out/attack_{ds}_{a.cohort}_{a.donor}_{a.embed_mode}{a.tag}.json'
    with open(outp,'w') as f: json.dump(results,f,indent=2)
    print('SAVED',outp,flush=True)

if __name__=='__main__': main()
