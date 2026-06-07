#!/usr/bin/env bash
# KAIROS × THEIA-E3 chain（GPU 优先）：
# 等 ORTHRUS v2 chain 完成（避免 GPU 争用）→ datapreprocess.py → graph_learning.py → benign attack
LOG=/root/kairos_theia_chain.log
echo "[$(date)] KAIROS THEIA chain start" > $LOG

# 1) 等 1r.json + 6r.json 就绪
echo "[$(date)] waiting 1r.json available..." >> $LOG
while [ ! -f /root/autodl-tmp/theia_raw/ta1-theia-e3-official-1r.json ] && \
      [ ! -f /root/autodl-tmp/theia_raw/ta1-theia-e3-official-1r.bin.json ]; do
  sleep 60
done
echo "[$(date)] 1r.json ready" >> $LOG

# 2) 等 ORTHRUS v2 pipeline 完成（v2 chain 完成 = GPU 释放）
echo "[$(date)] waiting V2 CHAIN COMPLETE (GPU release)..." >> $LOG
while ! grep -q "V2 CHAIN COMPLETE" /root/orthrus_theia_v2_chain.log 2>/dev/null; do sleep 60; done
echo "[$(date)] GPU released" >> $LOG

# 3) Create PG DB
export PGPASSWORD=postgres
su postgres -c "psql -p 5432 -tAc \"SELECT 1 FROM pg_database WHERE datname='tc_theia_e3_db'\"" 2>>$LOG | grep -q 1 || \
  su postgres -c "createdb -p 5432 tc_theia_e3_db" >>$LOG 2>&1

# 4) 跑 datapreprocess (CPU 用 kairos env)
PY_K=/root/miniconda3/envs/kairos/bin/python
cd /root
echo "[$(date)] running datapreprocess..." >> $LOG
$PY_K /root/kairos_theia_datapreprocess.py >> /root/kairos_theia_datapre_run.log 2>&1
echo "[$(date)] datapreprocess_rc=$?" >> $LOG

# 5) 跑 graph_learning (GPU 用 magicgpu env)
PY_G=/root/miniconda3/envs/magicgpu/bin/python
cd /root
echo "[$(date)] running graph_learning (GPU)..." >> $LOG
$PY_G /root/kairos_theia_graph_learning.py >> /root/kairos_theia_learning_run.log 2>&1
echo "[$(date)] graph_learning_rc=$?" >> $LOG

# 6) Attack (benign-only injection, complete via kairos_attack.py adapted)
# TODO: 待 baseline 完成后启 attack

echo "[$(date)] KAIROS THEIA CHAIN COMPLETE" >> $LOG
