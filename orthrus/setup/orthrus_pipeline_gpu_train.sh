#!/usr/bin/env bash
# ORTHRUS GPU pipeline — 自训 from scratch（不用 pretrained，保证 w2v ↔ model 一致性）
# 用 README 推荐参数：dropout=0.25, lr=0.001, num_epochs=6 (yml default), seed=4, PYTHONHASHSEED=0
set -e
LOG=/root/orthrus_pipeline_gpu_train.log
echo "[$(date)] orthrus_pipeline_gpu_train start" > $LOG

cd /root/autodl-tmp/repos/orthrus/src
nohup env PYTHONHASHSEED=0 /root/miniconda3/envs/magicgpu/bin/python orthrus.py CADETS_E3 \
    --model orthrus --seed 4 \
    --detection.gnn_training.encoder.graph_attention.dropout=0.25 \
    --detection.gnn_training.lr=0.001 \
    --detection.gnn_training.num_epochs=6 \
    >> /root/orthrus_pipeline_gpu_train_run.log 2>&1 &
PIPE_PID=$!
echo "PIPE_PID=$PIPE_PID" >> $LOG
disown
echo "PIPE_GPU_TRAIN_LAUNCHED PID=$PIPE_PID"
