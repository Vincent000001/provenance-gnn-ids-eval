#!/usr/bin/env bash
# 服务器端 ORTHRUS data ingest 启动器
# 流程：建表 schema → 跑 create_database/cadets_e3.py → 灌入 36GB JSON 到 PG
# 后台 detached 执行，主对话用 polling 看进度

set -e
LOG=/root/orthrus_ingest.log
echo "[$(date)] orthrus_ingest start" > $LOG

# 1) 建 4 张表 schema（DB cadets_e3 已存在）
su postgres -c "psql -p 5432 -d cadets_e3" <<'SQL' >>$LOG 2>&1
CREATE TABLE IF NOT EXISTS event_table (
    src_node VARCHAR, src_index_id VARCHAR, operation VARCHAR,
    dst_node VARCHAR, dst_index_id VARCHAR,
    event_uuid VARCHAR NOT NULL, timestamp_rec BIGINT, _id SERIAL PRIMARY KEY
);
CREATE UNIQUE INDEX IF NOT EXISTS event_table__id_uindex ON event_table (_id);

CREATE TABLE IF NOT EXISTS file_node_table (
    node_uuid VARCHAR NOT NULL, hash_id VARCHAR NOT NULL,
    path VARCHAR, index_id BIGINT,
    PRIMARY KEY (node_uuid, hash_id)
);
CREATE TABLE IF NOT EXISTS netflow_node_table (
    node_uuid VARCHAR NOT NULL, hash_id VARCHAR NOT NULL,
    src_addr VARCHAR, src_port VARCHAR, dst_addr VARCHAR, dst_port VARCHAR,
    index_id BIGINT, PRIMARY KEY (node_uuid, hash_id)
);
CREATE TABLE IF NOT EXISTS subject_node_table (
    node_uuid VARCHAR, hash_id VARCHAR, path VARCHAR, cmd VARCHAR, index_id BIGINT,
    PRIMARY KEY (node_uuid, hash_id)
);
SQL
echo "SCHEMA_rc=$?" >> $LOG

# 2) 启动 ORTHRUS create_database/cadets_e3.py main(cfg)
cd /root/autodl-tmp/repos/orthrus/src

# 后台 detached
nohup /root/miniconda3/envs/orthrus39/bin/python -c "
import sys; sys.path.insert(0, '.')
from config import get_default_cfg
import argparse
args = argparse.Namespace(cpu=True, from_weights=False, seed=0, dataset='CADETS_E3')
cfg = get_default_cfg(args)
cfg.dataset.name = 'CADETS_E3'
from create_database import cadets_e3
print('Starting ingest...', flush=True)
cadets_e3.main(cfg)
print('Done.', flush=True)
" >> /root/orthrus_ingest_run.log 2>&1 &
INGEST_PID=$!
echo "INGEST_PID=$INGEST_PID" >> $LOG
echo "[$(date)] orthrus_ingest launched PID=$INGEST_PID" >> $LOG

# 立即 disown 防止 SSH 关闭杀进程
disown
echo "INGEST_LAUNCHED"
