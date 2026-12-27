#!/usr/bin/env bash
# 装 luau 命令行（MIT）到 .tools/luau，离线看特效和它的测试用。只管 Linux；Mac 用 brew install luau。
set -euo pipefail
cd "$(dirname "$0")/.."
py=${PYTHON:-python3}
if ! command -v luau >/dev/null && [ ! -x .tools/luau ]; then
  mkdir -p .tools
  "$py" - https://github.com/luau-lang/luau/releases/download/0.751/luau-ubuntu.zip <<'PY'
import io, sys, urllib.request, zipfile
data = urllib.request.urlopen(sys.argv[1], timeout=120).read()
open(".tools/luau", "wb").write(zipfile.ZipFile(io.BytesIO(data)).read("luau"))
PY
  chmod +x .tools/luau
fi
