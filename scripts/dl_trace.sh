#!/usr/bin/env bash
TOKEN="${GDRIVE_TOKEN:?Set GDRIVE_TOKEN to your own Google OAuth token; the original was redacted}"
DIR=/root/autodl-tmp/tt_data; mkdir -p $DIR; cd $DIR
OUT=ta1-trace-e3-official-1.json.tar.gz; ID=1GG1aUnPjjzzdbxznVTN8X6oVfA-K4oIV; MD5=1533dd11f2e7a299d78cb2db4e08134b
LOG=/root/dl_trace.log; echo "TRACE_DL $(date)" > $LOG
for try in $(seq 1 200); do
  cur=$(md5sum "$OUT" 2>/dev/null | cut -d' ' -f1)
  if [ "$cur" = "$MD5" ]; then echo "OK md5" >> $LOG; break; fi
  curl -C - -s -x socks5h://127.0.0.1:1080 --max-time 600 \
    -H "Authorization: Bearer $TOKEN" \
    "https://www.googleapis.com/drive/v3/files/$ID?alt=media" -o "$OUT" >> $LOG 2>&1
  sz=$(stat -c%s "$OUT" 2>/dev/null || echo 0)
  echo "try $try size=$sz $(date +%H:%M:%S)" >> $LOG
  sleep 3
done
echo "TRACE_DLDONE $(date)" >> $LOG
