#!/usr/bin/env bash
# ORTHRUS GPU pipeline launcher（复用 magicgpu env：torch 2.1.0+cu121 + PyG GPU 扩展）
# 不加 --cpu → 走 GPU 路径；同样 --from_weights 跳过完整训练（仍跑 1 epoch fit）
set -e
LOG=/root/orthrus_pipeline_gpu.log
echo "[$(date)] orthrus_pipeline_gpu start" > $LOG

cd /root/autodl-tmp/repos/orthrus/src
nohup /root/miniconda3/envs/magicgpu/bin/python orthrus.py CADETS_E3 \
    --from_weights --model orthrus \
    >> /root/orthrus_pipeline_gpu_run.log 2>&1 &
PIPE_PID=$!
echo "PIPE_PID=$PIPE_PID" >> $LOG
disown
echo "PIPE_GPU_LAUNCHED PID=$PIPE_PID"
