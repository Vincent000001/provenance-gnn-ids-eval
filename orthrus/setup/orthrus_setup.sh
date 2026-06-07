#!/usr/bin/env bash
# 服务器端 ORTHRUS patch + DB 准备脚本
# 前置：orthrus39 env 已构建、PostgreSQL 已在 /root/autodl-tmp/pgdata 跑（与 magic38 共用）

set -e
ROOT=/root/autodl-tmp/repos/orthrus
LOG=/root/orthrus_setup.log
echo "[$(date)] orthrus_setup start" > $LOG

# 1) 调整 src/config.py：host/raw_dir/artifact_dir
/root/miniconda3/envs/orthrus39/bin/python - <<'PY' 2>>$LOG
import re
p = "/root/autodl-tmp/repos/orthrus/src/config.py"
s = open(p).read()
# host: 'postgres' -> 'localhost'
s = s.replace("\"host\": 'postgres'", "\"host\": 'localhost'")
# raw_dir for CADETS_E3 only -> /root/autodl-tmp/kairos_raw
s = re.sub(
    r'("CADETS_E3":\s*\{\s*\n\s*"raw_dir":\s*)"/data/"',
    r'\1"/root/autodl-tmp/kairos_raw/"',
    s, count=1)
# artifact dir -> /root/autodl-tmp/orthrus_artifacts
s = s.replace('ROOT_ARTIFACT_DIR = "./artifacts"',
              'ROOT_ARTIFACT_DIR = "/root/autodl-tmp/orthrus_artifacts"')
open(p, "w").write(s)
print("CONFIG_PATCHED")
PY
echo "PATCH_rc=$?" >> $LOG

# 2) 创建 PostgreSQL DB: cadets_e3
export PGPASSWORD=postgres
su postgres -c "psql -p 5432 -tAc \"SELECT 1 FROM pg_database WHERE datname='cadets_e3'\"" 2>>$LOG | grep -q 1 || \
  su postgres -c "createdb -p 5432 cadets_e3" >>$LOG 2>&1
echo "DB_rc=$?" >> $LOG

# 3) 给 postgres 用户设密码以匹配 ORTHRUS DATABASE_DEFAULT_CONFIG
su postgres -c "psql -p 5432 -c \"ALTER USER postgres PASSWORD 'postgres';\"" >>$LOG 2>&1
echo "PWD_rc=$?" >> $LOG

# 4) 创建 artifact 目录
mkdir -p /root/autodl-tmp/orthrus_artifacts
echo "MKDIR_rc=$?" >> $LOG

# 5) 验证连通
/root/miniconda3/envs/orthrus39/bin/python - <<'PY' 2>>$LOG
import psycopg2
try:
    c = psycopg2.connect(host="localhost", user="postgres", password="postgres", port=5432, database="cadets_e3")
    c.close()
    print("DB_CONN_OK")
except Exception as e:
    print("DB_CONN_FAIL", e)
PY
echo "VERIFY_rc=$?" >> $LOG

# 6) 验证 ORTHRUS 入口可被解析
cd $ROOT
/root/miniconda3/envs/orthrus39/bin/python -c "
import sys; sys.path.insert(0, 'src')
from config import DATASET_DEFAULT_CONFIG
print('RAW_DIR=', DATASET_DEFAULT_CONFIG['CADETS_E3']['raw_dir'])
print('ORTHRUS_CFG_OK')
" >>$LOG 2>&1
echo "ENTRY_rc=$?" >> $LOG

echo "[$(date)] orthrus_setup done" >> $LOG
tail -20 $LOG
