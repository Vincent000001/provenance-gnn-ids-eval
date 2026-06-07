#!/usr/bin/env bash
C=/root/miniconda3/bin/conda
PY=/root/miniconda3/envs/magic38/bin/python
echo "FIX2 $(date)" > /root/mkl_fix2.log
$C install -n magic38 -y -c conda-forge "mkl=2024.0.0" "intel-openmp=2024.0.0" >> /root/mkl_fix2.log 2>&1
echo "rc=$?" >> /root/mkl_fix2.log
$C list -n magic38 2>/dev/null | grep -iE "^mkl |^intel-openmp" >> /root/mkl_fix2.log
$PY -c "import torch,dgl;print('IMPORT_OK',torch.__version__,dgl.__version__)" >> /root/mkl_fix2.log 2>&1
echo "FIX2DONE" >> /root/mkl_fix2.log
