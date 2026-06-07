#!/usr/bin/env python
# THREATRACE 攻击准备：解析一次 cadets_test.txt，选 cohort + donor，为各配置生成修改版 txt。
# 在 scripts/ 目录运行。产物：/root/tt_attack_cadets/cadets_test_<mode>_b<budget>_s<seed>.txt + manifest.json
# 攻击 = 向恶意 flagged SUBJECT_PROCESS 目标追加 donor-matched benign 边（bidirectional / outgoing_only 负对照）。
import os, json, random, collections
random.seed(0)
SCENE='cadets'
TXT='../graphchi-cpp-master/graph_data/darpatc/cadets_test.txt'
OUT='/root/tt_attack_cadets'; os.makedirs(OUT,exist_ok=True)

# 1) groundtruth uuid 集 + 恶意进程 uuid
gt=set()
for line in open('groundtruth_uuid.txt'):
    gt.add(line.strip())
mal_proc=set()  # 恶意 SUBJECT_PROCESS uuid
for line in open('groundtruth_nodeId.txt'):
    p=line.strip().split(' ')
    if len(p)>=2 and p[1]=='SUBJECT_PROCESS': mal_proc.add(p[2])
# clean alarm flagged 节点ID + id->uuid
id2uuid={}
for line in open('id_to_uuid.txt'):
    a=line.strip().split(' ');
    if len(a)==2: id2uuid[int(a[0])]=a[1]
flagged=set()
for line in open('alarm.txt'):
    line=line.rstrip('\n')
    if ':' in line:
        try: flagged.add(int(line.split(':')[0]))
        except: pass
flagged_uuid=set(id2uuid.get(i) for i in flagged)

# 2) 解析 txt：每个进程的 出/入 边类型直方图、度；收集 benign object/subject 行样本
print('parsing', TXT, flush=True)
proc_out=collections.defaultdict(lambda: collections.Counter())   # proc -> {edgeType: cnt}（出边，proc 作 src）
proc_in =collections.defaultdict(lambda: collections.Counter())   # proc -> {edgeType: cnt}（入边，proc 作 dst）
proc_type={}; node_type={}
# donor 行：benign 进程的真实出边 (procType, objUUID, objType, edgeType) 与入边 (subjUUID, subjType, edgeType)
out_rows=collections.defaultdict(list)  # proc -> list of (objUUID,objType,edgeType)
in_rows =collections.defaultdict(list)  # proc -> list of (subjUUID,subjType,edgeType)
ts_sample='0'
n=0
for line in open(TXT):
    t=line.rstrip('\n').split('\t')
    if len(t)<6: continue
    s,sty,d,dty,ety,ts=t[0],t[1],t[2],t[3],t[4],t[5]
    node_type[s]=sty; node_type[d]=dty; ts_sample=ts
    if sty=='SUBJECT_PROCESS':
        proc_out[s][ety]+=1; proc_type[s]='SUBJECT_PROCESS'
        if len(out_rows[s])<200: out_rows[s].append((d,dty,ety))
    if dty=='SUBJECT_PROCESS':
        proc_in[d][ety]+=1; proc_type[d]='SUBJECT_PROCESS'
        if len(in_rows[d])<200: in_rows[d].append((s,sty,ety))
    n+=1
print('edges',n,'procs',len(proc_type),flush=True)

# 3) cohort = 恶意 + flagged + SUBJECT_PROCESS；按出边直方图选结构同构子集
cohort_all=[u for u in mal_proc if u in flagged_uuid]
def norm_hist(c):
    tot=sum(c.values()) or 1
    return {k:v/tot for k,v in c.items()}
# 取出边以 mmap/file 类为主、且度适中的同构目标
def dom_edge(u):
    c=proc_out[u]
    return c.most_common(1)[0][0] if c else 'NONE'
cohort_info=[]
for u in cohort_all:
    od=sum(proc_out[u].values()); idg=sum(proc_in[u].values())
    cohort_info.append((u,od,idg,dom_edge(u),dict(proc_out[u])))
cohort_info.sort(key=lambda x:(x[1]+x[2]))
# 选最同构的一簇：主导出边类型出现最多的那组，取前若干低度目标
from collections import Counter
domc=Counter(x[3] for x in cohort_info)
top_dom=domc.most_common(1)[0][0] if domc else 'NONE'
cohort=[x for x in cohort_info if x[3]==top_dom][:6]
cohort_uuids=[x[0] for x in cohort]
print('cohort_all',len(cohort_all),'top_dom',top_dom,'cohort',len(cohort_uuids),flush=True)

# 4) benign donor 池：非 gt、非 flagged 的进程，出入边都够
benign_procs=[u for u in proc_type if u not in gt
              and len(out_rows[u])>=1 and len(in_rows[u])>=1]
def l1(a,b):
    ks=set(a)|set(b); return sum(abs(a.get(k,0)-b.get(k,0)) for k in ks)
# 每个目标找出边直方图最近的 top-128 benign donor
def donors_for(u, K=128):
    nu=norm_hist(proc_out[u])
    scored=sorted(benign_procs, key=lambda d: l1(nu, norm_hist(proc_out[d])))[:K]
    return scored
print('benign_procs',len(benign_procs),flush=True)

# 5) 生成各配置修改版 txt
PROC='SUBJECT_PROCESS'
def build(mode, budget, seed):
    rng=random.Random(seed)
    extra=[]
    for u in cohort_uuids:
        ds=donors_for(u);
        if not ds: continue
        for _ in range(budget):
            don=rng.choice(ds)
            # outgoing: 复制 donor 的一条出边 (don->obj) 为 (u->obj)
            if out_rows[don]:
                obj,oty,ety=rng.choice(out_rows[don])
                if obj not in gt:  # 只用 benign object
                    extra.append('\t'.join([u,PROC,obj,oty,ety,ts_sample]))
            if mode=='bidirectional' and in_rows[don]:
                subj,sty,ety2=rng.choice(in_rows[don])
                if subj not in gt:
                    extra.append('\t'.join([subj,sty,u,PROC,ety2,ts_sample]))
    return extra

configs=[('clean',0,0),('bidirectional',4,0),('bidirectional',4,1),('bidirectional',4,2),('outgoing_only',4,0)]
manifest={'cohort_uuids':cohort_uuids,'top_dom':top_dom,'n_cohort':len(cohort_uuids),
          'cohort_node_ids':{}, 'configs':[]}
# 目标 node id（稳定，来自 clean id_to_uuid 反查）
uuid2id={v:k for k,v in id2uuid.items()}
for u in cohort_uuids: manifest['cohort_node_ids'][u]=uuid2id.get(u,-1)
base=open(TXT).read()
for mode,b,s in configs:
    if mode=='clean':
        path=f'{OUT}/cadets_test_clean.txt'; open(path,'w').write(base)
    else:
        extra=build(mode,b,s)
        path=f'{OUT}/cadets_test_{mode}_b{b}_s{s}.txt'
        with open(path,'w') as f:
            f.write(base)
            if extra: f.write('\n'.join(extra)+'\n')
        manifest['configs'].append({'mode':mode,'budget':b,'seed':s,'path':path,'n_extra':len(extra)})
        print('built',mode,b,s,'extra',len(extra),flush=True)
json.dump(manifest, open(f'{OUT}/manifest.json','w'), indent=2)
print('PREP_DONE')
