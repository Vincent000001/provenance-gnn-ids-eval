#!/usr/bin/env bash
export LANG=C LC_ALL=C
PGBIN=/usr/lib/postgresql/14/bin
LOG=/root/pg_setup.log; echo "PGSTART $(date)" > $LOG
su postgres -c "export LANG=C LC_ALL=C; $PGBIN/pg_ctl -D /root/autodl-tmp/pgdata -l /root/autodl-tmp/pgdata/server.log start" >> $LOG 2>&1
sleep 4
su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -c \"ALTER USER postgres PASSWORD 'postgres';\"" >> $LOG 2>&1
su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -tc \"SELECT 1 FROM pg_database WHERE datname='tc_cadet_dataset_db'\"" | grep -q 1 || su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -c 'create database tc_cadet_dataset_db;'" >> $LOG 2>&1
su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -d tc_cadet_dataset_db -f /root/cadets_schema.sql" >> $LOG 2>&1
echo "=tables=" >> $LOG; su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -d tc_cadet_dataset_db -c '\dt'" >> $LOG 2>&1
echo "PGSTART_DONE" >> $LOG
