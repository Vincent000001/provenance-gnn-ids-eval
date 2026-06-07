#!/usr/bin/env bash
# gdown 经代理下 fivedirections tar（公开，无需 token），带 5 次重试
DIR=/root/autodl-tmp/tt_data; mkdir -p $DIR; cd $DIR
OUT=ta1-fivedirections-e3-official-2.json.tar.gz
ID=1BeP80zUUmm4eZl0UuU43PsKNkl_xgskj
LOG=/root/dl_fivedirections.log; echo "FD_DL $(date)" > $LOG
export https_proxy=socks5h://127.0.0.1:1080 http_proxy=socks5h://127.0.0.1:1080
for try in 1 2 3 4 5 6 7 8 9 10; do
  # gdown 6 续传：-c (continue) + -O 指定输出
  /root/miniconda3/bin/gdown -c "$ID" -O "$OUT" >> $LOG 2>&1
  sz=$(stat -c%s "$OUT" 2>/dev/null || echo 0)
  echo "try $try size=$sz $(date +%H:%M:%S)" >> $LOG
  # 简单验证：能否被 tar 读首部
  if tar -tzf "$OUT" >/dev/null 2>&1; then
    echo "OK $OUT tar valid size=$sz" >> $LOG
    md5sum "$OUT" >> $LOG
    break
  fi
  sleep 5
done
echo "FD_DLDONE $(date)" >> $LOG
