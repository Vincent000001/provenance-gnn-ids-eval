#!/usr/bin/env bash
# THREATRACE CADETS clean baseline。需先完成 parse（cadets_test.txt 就绪）。
PY=/root/miniconda3/envs/threatrace36/bin/python
cd /root/autodl-tmp/repos/threaTrace/scripts
LOG=/root/tt_baseline.log; echo "TTBASE $(date)" > $LOG
export GRAPHCHI_ROOT=$(readlink -f ../graphchi-cpp-master)
$PY setup.py >> $LOG 2>&1
rm -f ../models/*    # 清空 models（避免残留 checkpoint 维度错配）
cp ../example_models/darpatc/cadets/* ../models/ 2>>$LOG
cp ../groundtruth/cadets.txt groundtruth_uuid.txt 2>>$LOG   # 关键：手动准备 groundtruth
echo "=== test_darpatc cadets ===" >> $LOG
$PY test_darpatc.py --scene cadets >> $LOG 2>&1
echo "test_rc=$?" >> $LOG
echo "=== evaluate_darpatc ===" >> $LOG
$PY evaluate_darpatc.py >> $LOG 2>&1
echo "TTBASE_DONE $(date)" >> $LOG
