#!/usr/bin/env bash
# THEIA-E3 raw download via reverse SOCKS + OAuth token
# 不查 metadata，直接下，按 file ID 命名，下完判断格式
TOKEN="${GDRIVE_TOKEN:?Set GDRIVE_TOKEN to your own Google OAuth token; the original was redacted}"
DIR=/root/autodl-tmp/theia_raw
mkdir -p $DIR; cd $DIR
LOG=/root/dl_theia.log
echo "DL_THEIA_START $(date)" > $LOG

# 11 files: 8 data + ta3-java-consumer + 2 schemas
declare -A NAMES=(
  [1yksk4I9DBnl0Tca_Y0eaiNcpRNccB9sF]=ta1-theia-e3-official-1r.bin.tar.gz
  [10cecNtR3VsHfV0N-gNEeoVeB89kCnse5]=theia_data_2.tar.gz
  [10KZG-8ET9CRG9qc8OmEQMaCgf6uSEylD]=theia_data_3.tar.gz
  [1dWJecuLXZMksKAPo8348Q6L5DiccsS1u]=theia_data_4.tar.gz
  [1krhA9Rco7W5hZG6md3TqB1aH2FOjxBn3]=theia_data_5.tar.gz
  [1zbgWJgF7F0fI6JhViqQZoo6AWdoV5YFK]=theia_data_6.tar.gz
  [13rgPgHunDV1dSNX9U8bSOem56StlUmqF]=theia_data_7.tar.gz
  [1Kadc6CUTb4opVSDE4x6RFFnEy0P1cRp0]=theia_data_8.tar.gz
  [1Yg_487Ynr9gV3oRy3KmS2tOj8RNomVY6]=ta3-java-consumer.tar.gz
  [1oGMbSIZ73lh0xs8PUg--3Bj_wtC1q85-]=TCCDMDatum.avsc
  [1zVKApkZwuPsk3y8BnR1bWTqze929y1qp]=TCCDMDatum.avdl
)

for id in "${!NAMES[@]}"; do
  name="${NAMES[$id]}"
  echo "=== $name id=$id ===" >> $LOG
  if [ -s "$name" ]; then
    # Already-attempted file: try resume (curl -C -)
    : # fallthrough to curl with -C
  fi
  for try in $(seq 1 30); do
    before=$(stat -c%s "$name" 2>/dev/null || echo 0)
    curl -C - -s -x socks5h://127.0.0.1:1080 --max-time 1800 \
      -H "Authorization: Bearer $TOKEN" \
      "https://www.googleapis.com/drive/v3/files/$id?alt=media" -o "$name" >> $LOG 2>&1
    rc=$?
    after=$(stat -c%s "$name" 2>/dev/null || echo 0)
    echo "try $try rc=$rc size=$after (delta=$((after-before))) $(date +%H:%M:%S)" >> $LOG
    # break if curl ok + got data + delta zero on retry (means done)
    if [ $rc = 0 ] && [ $after -gt 0 ]; then
      if [ $try -ge 2 ] && [ $after = $before ]; then
        echo "OK $name size=$after (stable across retry)" >> $LOG
        break
      fi
      if [ $try = 1 ] && [ $after -gt 100000000 ]; then
        # Large file (>100MB) on first try: probably complete; verify by another retry
        continue
      fi
    fi
    sleep 5
  done
done

echo "DL_THEIA_DONE $(date)" >> $LOG
ls -la $DIR >> $LOG
