#!/usr/bin/env bash
C=/root/miniconda3/bin/conda
echo "TTENV $(date)" > /root/tt_env.log
$C create -y -n threatrace36 python=3.6.13 >> /root/tt_env.log 2>&1
echo "CREATE_rc=$?" >> /root/tt_env.log
P=/root/miniconda3/envs/threatrace36/bin/pip
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com torch==1.9.1 >> /root/tt_env.log 2>&1
echo "TORCH_rc=$?" >> /root/tt_env.log
# PyG 1.4.3 旧栈：torch-scatter/sparse/cluster + torch-geometric 1.4.3（需匹配 torch1.9 cpu 的 wheel 索引）
$P install torch-scatter==2.0.9 torch-sparse==0.6.12 torch-cluster==1.5.9 torch-spline-conv==1.2.1 -f https://data.pyg.org/whl/torch-1.9.1+cpu.html >> /root/tt_env.log 2>&1
echo "PYGDEPS_rc=$?" >> /root/tt_env.log
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com torch-geometric==1.4.3 scikit-learn xxhash psutil >> /root/tt_env.log 2>&1
echo "PYG_rc=$?" >> /root/tt_env.log
echo "TTDONE $(date)" >> /root/tt_env.log
