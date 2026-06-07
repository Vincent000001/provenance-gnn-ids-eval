#!/usr/bin/env bash
# 接着已完成的 graph_construction + featurization + training(1ep) 阶段，
# 只跑 testing → evaluation → tracing。修 torch.load 加 map_location='cpu'。
set -e
LOG=/root/orthrus_resume.log
echo "[$(date)] orthrus_resume start" > $LOG

# 1) Patch torch.load 加 map_location='cpu'
sed -i.bak2 "s|torch.load(os.path.join(cfg._from_weights_path, f\"{cfg.dataset.name}.pkl\"))|torch.load(os.path.join(cfg._from_weights_path, f\"{cfg.dataset.name}.pkl\"), map_location='cpu')|" /root/autodl-tmp/repos/orthrus/src/detection/orthrus_gnn_testing.py
echo "PATCH_rc=$?" >> $LOG
grep -c "map_location='cpu'" /root/autodl-tmp/repos/orthrus/src/detection/orthrus_gnn_testing.py >> $LOG

# 2) Resume launcher：直接调 testing + eval + tracing，跳过 graph/feat/train
cd /root/autodl-tmp/repos/orthrus/src
nohup /root/miniconda3/envs/orthrus39/bin/python -c "
import sys, time, argparse
sys.path.insert(0, '/root/autodl-tmp/repos/orthrus/src')
from config import get_default_cfg
from detection import orthrus_gnn_testing, evaluation
from attack_reconstruction import tracing
import wandb

args = argparse.Namespace(cpu=True, from_weights=True, seed=0, dataset='CADETS_E3',
                          wandb=False, run_from_training=False, model='orthrus', exp='', tags='')
cfg = get_default_cfg(args)
cfg.dataset.name = 'CADETS_E3'

# config 需要 task_path hash 计算；从 yacs cfg get
from config import get_yml_cfg
cfg = get_yml_cfg(args)

wandb.init(mode='disabled', project='orthrus_repo', name='CADETS_E3_resume', tags=['orthrus','resume'])

t0 = time.time(); orthrus_gnn_testing.main(cfg); t1 = time.time()
print(f'[resume] gnn_testing: {t1-t0:.1f}s', flush=True)
evaluation.main(cfg); t2 = time.time()
print(f'[resume] evaluation: {t2-t1:.1f}s', flush=True)
tracing.main(cfg); t3 = time.time()
print(f'[resume] tracing: {t3-t2:.1f}s', flush=True)
print(f'[resume] TOTAL: {t3-t0:.1f}s', flush=True)
wandb.finish()
print('Run finished.', flush=True)
" >> /root/orthrus_resume_run.log 2>&1 &
PID=$!
echo "RESUME_PID=$PID" >> $LOG
disown
echo "RESUME_LAUNCHED PID=$PID"
