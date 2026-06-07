#!/usr/bin/env bash
C=/root/miniconda3/bin/conda
PY=/root/miniconda3/envs/magic38/bin/python
echo "FIXSTART $(date)" > /root/mkl_fix.log
$C install -n magic38 -y pytorch=2.5.1 cpuonly "mkl=2024.0" "intel-openmp=2024.0" -c pytorch >> /root/mkl_fix.log 2>&1
echo "rc=$?" >> /root/mkl_fix.log
$C list -n magic38 2>/dev/null | grep -iE "^mkl|^intel-openmp|^pytorch " >> /root/mkl_fix.log
$PY -c "import torch,dgl;print('IMPORT_OK',torch.__version__,dgl.__version__)" >> /root/mkl_fix.log 2>&1
echo "FIXDONE $(date)" >> /root/mkl_fix.log
