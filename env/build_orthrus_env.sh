#!/usr/bin/env bash
C=/root/miniconda3/bin/conda
echo "ORTHRUS_ENV $(date)" > /root/orthrus_env.log
$C create -y -n orthrus39 python=3.9 >> /root/orthrus_env.log 2>&1
echo "CREATE_rc=$?" >> /root/orthrus_env.log
P=/root/miniconda3/envs/orthrus39/bin/pip
# 与 PIDSMaker Dockerfile 一致的核心依赖（除 torch_geometric 用 2.5.3）
$C install -n orthrus39 -y psycopg2 tqdm >> /root/orthrus_env.log 2>&1
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com \
  scikit-learn==1.2.0 networkx==2.8.7 xxhash==3.2.0 graphviz==0.20.1 \
  gensim==4.3.1 pytz==2024.1 pandas==2.2.2 yacs==0.1.8 wandb pyyaml >> /root/orthrus_env.log 2>&1
echo "PIP1_rc=$?" >> /root/orthrus_env.log
$C install -n orthrus39 -y pytorch==1.13.1 torchvision==0.14.1 torchaudio==0.13.1 cpuonly -c pytorch >> /root/orthrus_env.log 2>&1
echo "TORCH_rc=$?" >> /root/orthrus_env.log
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com mkl==2024.0.0 intel-openmp==2024.0.0 >> /root/orthrus_env.log 2>&1
$P install --no-cache-dir torch_geometric==2.5.3 >> /root/orthrus_env.log 2>&1
echo "PYG_rc=$?" >> /root/orthrus_env.log
$P install --no-cache-dir torch_scatter==2.1.1 torch_sparse==0.6.17 torch_cluster==1.6.1 torch_spline_conv==1.2.2 pyg_lib==0.2.0 -f https://data.pyg.org/whl/torch-1.13.0+cpu.html >> /root/orthrus_env.log 2>&1
echo "PYGEXT_rc=$?" >> /root/orthrus_env.log
$P uninstall -y scipy >> /root/orthrus_env.log 2>&1
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com scipy==1.10.1 numpy==1.26.4 >> /root/orthrus_env.log 2>&1
/root/miniconda3/envs/orthrus39/bin/python -c "import torch,torch_geometric,torch_scatter,gensim,psycopg2;print('ORTHRUS_OK',torch.__version__,torch_geometric.__version__)" >> /root/orthrus_env.log 2>&1
echo "ORTHRUS_DONE $(date)" >> /root/orthrus_env.log
