#!/usr/bin/env bash
# 服务器端 ORTHRUS 主 pipeline 启动器（baseline from weights）
# graph_construction → word2vec → embed_edges → gnn_testing(from weights) → evaluation → tracing
set -e
LOG=/root/orthrus_pipeline.log
echo "[$(date)] orthrus_pipeline start" > $LOG

cd /root/autodl-tmp/repos/orthrus/src
# 重要：用 --from_weights 跳过 gnn_training，复用 weights/CADETS_E3.pkl
# 用 --cpu 走 CPU 路径（环境只装了 torch 1.13.1+cpu）
# wandb 不指定 → disabled
nohup /root/miniconda3/envs/orthrus39/bin/python orthrus.py CADETS_E3 \
    --from_weights --cpu --model orthrus \
    >> /root/orthrus_pipeline_run.log 2>&1 &
PIPE_PID=$!
echo "PIPE_PID=$PIPE_PID" >> $LOG
disown
echo "PIPE_LAUNCHED PID=$PIPE_PID"
