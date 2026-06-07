#!/usr/bin/env bash
C=/root/miniconda3/bin/conda
echo "GPUBUILD $(date)" > /root/gpu_env.log
$C create -y -n magicgpu python=3.10 >> /root/gpu_env.log 2>&1
echo "CREATE_rc=$?" >> /root/gpu_env.log
P=/root/miniconda3/envs/magicgpu/bin/pip
# torch cu121 (支持 4090 sm_89)，aliyun pypi（大但可靠）
$P install -i https://mirrors.aliyun.com/pypi/simple --trusted-host mirrors.aliyun.com torch==2.1.0 numpy==1.24.4 scikit-learn==1.2.2 xxhash mkl==2024.0.0 intel-openmp==2024.0.0 >> /root/gpu_env.log 2>&1
echo "TORCH_rc=$?" >> /root/gpu_env.log
# dgl cu118 for torch2.1 (4090 ok)
$P install dgl==1.1.3+cu118 -f https://data.dgl.ai/wheels/cu118/repo.html >> /root/gpu_env.log 2>&1
echo "DGL_rc=$?" >> /root/gpu_env.log
/root/miniconda3/envs/magicgpu/bin/python -c "import torch,dgl;print('GPUENV_OK',torch.__version__,dgl.__version__,'cuda',torch.cuda.is_available())" >> /root/gpu_env.log 2>&1
echo "GPUDONE $(date)" >> /root/gpu_env.log
