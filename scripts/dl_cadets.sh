#!/usr/bin/env bash
TOKEN="${GDRIVE_TOKEN:?Set GDRIVE_TOKEN to your own Google OAuth token; the original was redacted}"
DIR=/root/autodl-tmp/tt_data; mkdir -p $DIR; cd $DIR
declare -A FILES=(
 ["ta1-cadets-e3-official.json.tar.gz"]="1AcWrYiBmgAqp7DizclKJYYJJBQbnDMfb b0751df792368f5fb7976df4f239cc3a"
 ["ta1-cadets-e3-official-2.json.tar.gz"]="1EycO23tEvZVnN3VxOHZ7gdbSCwqEZTI1 ead9aeabff097448168185de16949a60"
)
LOG=/root/dl_cadets.log; echo "DLSTART $(date)" > $LOG
for name in "${!FILES[@]}"; do
  read id md5 <<< "${FILES[$name]}"
  echo "=== $name id=$id ===" >> $LOG
  for try in $(seq 1 200); do
    cur=$(md5sum "$name" 2>/dev/null | cut -d' ' -f1)
    if [ "$cur" = "$md5" ]; then echo "OK $name md5 verified" >> $LOG; break; fi
    curl -C - -s -x socks5h://127.0.0.1:1080 --max-time 600 \
      -H "Authorization: Bearer $TOKEN" \
      "https://www.googleapis.com/drive/v3/files/$id?alt=media" -o "$name" >> $LOG 2>&1
    sz=$(stat -c%s "$name" 2>/dev/null || echo 0)
    echo "try $try size=$sz $(date +%H:%M:%S)" >> $LOG
    sleep 3
  done
done
echo "DLDONE $(date)" >> $LOG
md5sum $DIR/*.tar.gz >> $LOG 2>&1
