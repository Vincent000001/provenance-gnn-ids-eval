#!/usr/bin/env bash
C=/root/miniconda3/bin/conda
P=/root/miniconda3/envs/kairos/bin/pip
echo "KAIROSENV $(date)" > /root/kairos_env.log
$C create -y -n kairos python=3.9 >> /root/kairos_env.log 2>&1
echo "CREATE_rc=$?" >> /root/kairos_env.log
$C install -n kairos -y pytorch==1.13.1 torchvision==0.14.1 torchaudio==0.13.1 cpuonly -c pytorch >> /root/kairos_env.log 2>&1
echo "TORCH_rc=$?" >> /root/kairos_env.log
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com mkl==2024.0.0 intel-openmp==2024.0.0 scikit-learn==1.2.0 networkx==2.8.7 xxhash==3.2.0 graphviz==0.20.1 pandas==2.0.3 psycopg2-binary pyyaml tqdm yacs python-louvain >> /root/kairos_env.log 2>&1
echo "PIP1_rc=$?" >> /root/kairos_env.log
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com torch_geometric==2.0.0 >> /root/kairos_env.log 2>&1
echo "PYG_rc=$?" >> /root/kairos_env.log
$P install torch_scatter torch_sparse torch_cluster torch_spline_conv pyg_lib -f https://data.pyg.org/whl/torch-1.13.0+cpu.html >> /root/kairos_env.log 2>&1
echo "PYGEXT_rc=$?" >> /root/kairos_env.log
/root/miniconda3/envs/kairos/bin/python -c "import torch,torch_geometric,torch_scatter,torch_sparse,psycopg2,networkx,sklearn;print('KAIROS_ENV_OK',torch.__version__,torch_geometric.__version__)" >> /root/kairos_env.log 2>&1
echo "KAIROSENV_DONE $(date)" >> /root/kairos_env.log
