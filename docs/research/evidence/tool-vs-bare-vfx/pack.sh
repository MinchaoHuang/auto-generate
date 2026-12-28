#!/bin/bash
# 把 capture.py 的原图裁成 3:2、缩到 900 宽的 JPEG（macOS 自带的 sips）：pack.sh <截图目录> <输出目录>
set -e
for d in "$1"/s*/; do
  n=$(basename "$d"); mkdir -p "$2/$n"
  for p in "$d"*.png; do
    h=$(sips -g pixelHeight "$p" | awk '/pixelHeight/{print $2}')
    sips -c "$h" $((h * 3 / 2)) "$p" --out /tmp/fx_crop.png >/dev/null
    sips -Z 900 -s format jpeg -s formatOptions 80 /tmp/fx_crop.png --out "$2/$n/$(basename "$p" .png).jpg" >/dev/null
  done
done
cp "$1/log.json" "$2/"
