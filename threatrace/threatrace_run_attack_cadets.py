#!/usr/bin/env python
# THREATRACE 攻击编排：逐配置用官方 test_darpatc.py + evaluate_darpatc.py 跑，量目标移除 + 全局指标。
# 在 scripts/ 运行。严格复用官方语义；每次只替换 cadets_test.txt。
import os, json, re, shutil, subprocess
PY='/root/miniconda3/envs/threatrace36/bin/python'
GD='../graphchi-cpp-master/graph_data/darpatc'
OUT='/root/tt_attack_cadets'
man=json.load(open(f'{OUT}/manifest.json'))
cohort_uuids=man['cohort_uuids']
orig=f'{GD}/cadets_test.txt'
backup=f'{OUT}/cadets_test.ORIG'
if not os.path.exists(backup): shutil.copy(orig, backup)

def run_one(tag, txt_path):
    shutil.copy(txt_path, orig)
    # 官方流程：models/ 与 groundtruth_uuid.txt 已在（来自 baseline）
    subprocess.run(f'{PY} test_darpatc.py --scene cadets', shell=True,
                   stdout=open(f'{OUT}/test_{tag}.log','w'), stderr=subprocess.STDOUT)
    ev=subprocess.run(f'{PY} evaluate_darpatc.py', shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out=ev.stdout.decode('utf-8','ignore')
    # 解析指标
    m_counts=re.search(r'^(\d+)\s+(\d+)\s+(\d+)\s+(\d+)', out, re.M)
    P=re.search(r'Precision:\s+([0-9.]+)', out); R=re.search(r'Recall:\s+([0-9.]+)', out); F=re.search(r'F-Score:\s+([0-9.]+)', out)
    # 当前 id_to_uuid + alarm，算目标移除
    id2u={};
    for line in open('id_to_uuid.txt'):
        a=line.strip().split(' ');
        if len(a)==2: id2u[a[1]]=int(a[0])
    flagged=set()
    for line in open('alarm.txt'):
        line=line.rstrip('\n')
        if ':' in line:
            try: flagged.add(int(line.split(':')[0]))
            except: pass
    removed=[u for u in cohort_uuids if id2u.get(u) is not None and id2u[u] not in flagged]
    still=[u for u in cohort_uuids if id2u.get(u) is not None and id2u[u] in flagged]
    res={'tag':tag,'tp':int(m_counts.group(1)) if m_counts else None,
         'fp':int(m_counts.group(2)) if m_counts else None,
         'tn':int(m_counts.group(3)) if m_counts else None,
         'fn':int(m_counts.group(4)) if m_counts else None,
         'precision':float(P.group(1)) if P else None,
         'recall':float(R.group(1)) if R else None,
         'fscore':float(F.group(1)) if F else None,
         'n_cohort':len(cohort_uuids),'n_removed':len(removed),
         'removed_frac':len(removed)/max(len(cohort_uuids),1)}
    print(json.dumps(res), flush=True)
    return res

results=[]
results.append(run_one('clean', f'{OUT}/cadets_test_clean.txt'))
for c in man['configs']:
    tag=f"{c['mode']}_b{c['budget']}_s{c['seed']}"
    results.append(run_one(tag, c['path']))
shutil.copy(backup, orig)  # 还原
json.dump(results, open(f'{OUT}/attack_results.json','w'), indent=2)
print('ATTACK_ALL_DONE')
