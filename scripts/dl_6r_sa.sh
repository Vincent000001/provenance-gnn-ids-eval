#!/usr/bin/env bash
# Download 6r.json.tar.gz (1.5GB) via SA token
TOKEN="$1"
[ -z "$TOKEN" ] && { echo "FATAL: token required"; exit 1; }
DIR=/root/autodl-tmp/theia_raw
cd $DIR
LOG=/root/dl_6r_sa.log
echo "DL_6R_START $(date)" > $LOG

# 6r.json.tar.gz ID (from metadata: 1Kadc6CUTb4opVSDE4x6RFFnEy0P1cRp0 → 6r.json.tar.gz, 1546MB)
ID=1Kadc6CUTb4opVSDE4x6RFFnEy0P1cRp0
NAME=ta1-theia-e3-official-6r.json.tar.gz
SIZE=1546028723

for try in $(seq 1 60); do
  before=$(stat -c%s "$NAME" 2>/dev/null || echo 0)
  if [ "$before" = "$SIZE" ]; then
    echo "OK $NAME complete $before" >> $LOG
    break
  fi
  curl -C - -s -x socks5h://127.0.0.1:1080 --max-time 3600 \
    -H "Authorization: Bearer $TOKEN" \
    "https://www.googleapis.com/drive/v3/files/$ID?alt=media" -o "$NAME" >> $LOG 2>&1
  rc=$?
  after=$(stat -c%s "$NAME" 2>/dev/null || echo 0)
  echo "try $try rc=$rc size=$after (delta=$((after-before))) $(date +%H:%M:%S)" >> $LOG
  [ "$after" = "$SIZE" ] && break
  sleep 5
done

echo "DL_6R_DONE $(date)" >> $LOG
