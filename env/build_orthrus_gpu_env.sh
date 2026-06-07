#!/usr/bin/env bash
# 构建 orthrus39gpu env：torch 2.0.1+cu118（4090 sm_89 兼容）+ GPU PyG 扩展
# 不动现有 orthrus39 env（CPU pipeline 还在跑）
C=/root/miniconda3/bin/conda
LOG=/root/orthrus_gpu_env.log
echo "ORTHRUS_GPU_ENV $(date)" > $LOG

# 1) 创建独立 env
$C create -y -n orthrus39gpu python=3.9 >> $LOG 2>&1
echo "CREATE_rc=$?" >> $LOG

P=/root/miniconda3/envs/orthrus39gpu/bin/pip

# 2) 装 torch 2.0.1 + cu118（4090 sm_89 兼容，与 magicgpu 已验路径一致）
$C install -n orthrus39gpu -y pytorch==2.0.1 pytorch-cuda=11.8 -c pytorch -c nvidia >> $LOG 2>&1
echo "TORCH_GPU_rc=$?" >> $LOG

# 3) 装非 torch 核心依赖（aliyun 镜像）
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com \
    scikit-learn==1.2.0 networkx==2.8.7 xxhash==3.2.0 graphviz==0.20.1 \
    gensim==4.3.1 pytz==2024.1 pandas==2.2.2 yacs==0.1.8 wandb pyyaml \
    nltk igraph matplotlib seaborn \
    scipy==1.10.1 numpy==1.26.4 \
    psycopg2-binary tqdm >> $LOG 2>&1
echo "PIP1_rc=$?" >> $LOG

# 4) 装 PyG 2.5.3 + GPU 版扩展（与 torch 2.0+cu118 对应的 wheel）
$P install --no-cache-dir torch_geometric==2.5.3 >> $LOG 2>&1
echo "PYG_rc=$?" >> $LOG
$P install --no-cache-dir \
    torch_scatter==2.1.1 torch_sparse==0.6.17 torch_cluster==1.6.1 torch_spline_conv==1.2.2 pyg_lib==0.2.0 \
    -f https://data.pyg.org/whl/torch-2.0.0+cu118.html >> $LOG 2>&1
echo "PYGEXT_rc=$?" >> $LOG

# 5) MKL 兼容性修复（与 orthrus39 CPU env 同坑）
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com \
    mkl==2024.0.0 intel-openmp==2024.0.0 >> $LOG 2>&1

# 6) 验证 GPU + import 链
/root/miniconda3/envs/orthrus39gpu/bin/python - <<'PY' >> $LOG 2>&1
import torch
print("TORCH=", torch.__version__)
print("CUDA_AVAIL=", torch.cuda.is_available())
print("CUDA_DEV=", torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)
print("CC_MAJOR=", torch.cuda.get_device_capability(0) if torch.cuda.is_available() else None)
import torch_geometric, torch_scatter, torch_sparse, torch_cluster
print("PYG=", torch_geometric.__version__)
# 真的跑一次 GPU 算子，验证 sm_89 kernel
x = torch.randn(100, 32, device="cuda")
y = x @ x.T
print("GPU_MATMUL_OK", y.shape, y.device)
# 验证 ORTHRUS import 链（与 CPU env 共用 src 路径）
import sys; sys.path.insert(0, "/root/autodl-tmp/repos/orthrus/src")
import provnet_utils
from create_database import cadets_e3
print("ORTHRUS_IMPORT_OK")
PY
echo "VERIFY_rc=$?" >> $LOG

echo "ORTHRUS_GPU_DONE $(date)" >> $LOG
tail -10 $LOG
