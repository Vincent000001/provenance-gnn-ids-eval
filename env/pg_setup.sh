#!/usr/bin/env bash
export LANG=C LC_ALL=C
PGBIN=/usr/lib/postgresql/14/bin
LOG=/root/pg_setup.log; echo "PGSETUP $(date)" > $LOG
chmod 711 /root /root/autodl-tmp
rm -rf /root/autodl-tmp/pgdata; mkdir -p /root/autodl-tmp/pgdata; chown postgres:postgres /root/autodl-tmp/pgdata; chmod 700 /root/autodl-tmp/pgdata
mkdir -p /var/run/postgresql; chown postgres:postgres /var/run/postgresql
su postgres -c "export LANG=C LC_ALL=C; $PGBIN/initdb --locale=C -E UTF8 -D /root/autodl-tmp/pgdata -A trust" >> $LOG 2>&1
printf "unix_socket_directories = '/var/run/postgresql'\nlisten_addresses = 'localhost'\nport = 5432\nshared_buffers = 4GB\nwork_mem = 256MB\n" >> /root/autodl-tmp/pgdata/postgresql.conf
chown postgres:postgres /root/autodl-tmp/pgdata/postgresql.conf
su postgres -c "export LANG=C LC_ALL=C; $PGBIN/pg_ctl -D /root/autodl-tmp/pgdata -l /root/pg.log start" >> $LOG 2>&1
sleep 4
su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -c \"ALTER USER postgres PASSWORD 'postgres';\"" >> $LOG 2>&1
su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -c 'create database tc_cadet_dataset_db;'" >> $LOG 2>&1
su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -d tc_cadet_dataset_db -f /root/cadets_schema.sql" >> $LOG 2>&1
echo "=tables=" >> $LOG; su postgres -c "export LANG=C LC_ALL=C; psql -h /var/run/postgresql -d tc_cadet_dataset_db -c '\dt'" >> $LOG 2>&1
echo "PGSETUP_DONE" >> $LOG
