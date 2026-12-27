#!/usr/bin/env bash
# 没有 Studio 和 Blender 的 Linux 机器（云端容器）上，装好离线渲染：写动作、自查、评审、返工、看特效都能跑。
# luau 命令行（MIT）用来离线跑特效模板，装在 .tools/。
# 用 pip 上的 bpy（Blender 官方的 Python 包，GPL，只在本机渲染用，不随游戏分发），放在仓库的 .venv-bpy/，不影响系统 Python。
set -euo pipefail
cd "$(dirname "$0")/.."
if ! ldconfig -p | grep -q libEGL.so.1; then
  sudo=""; [ "$(id -u)" = 0 ] || sudo="sudo"
  $sudo apt-get update -qq
  $sudo apt-get install -y -qq libegl1 libgl1 libxkbcommon0 libsm6 libxi6 libxxf86vm1 libxfixes3 libxrender1
fi
py=${PYTHON:-python3}
[ -x .venv-bpy/bin/python ] || "$py" -m venv .venv-bpy
.venv-bpy/bin/python -c "import bpy" 2>/dev/null || .venv-bpy/bin/pip install -q bpy
if ! command -v luau >/dev/null && [ ! -x .tools/luau ]; then
  mkdir -p .tools
  "$py" - https://github.com/luau-lang/luau/releases/download/0.751/luau-ubuntu.zip <<'PY'
import io, sys, urllib.request, zipfile
data = urllib.request.urlopen(sys.argv[1], timeout=120).read()
open(".tools/luau", "wb").write(zipfile.ZipFile(io.BytesIO(data)).read("luau"))
PY
  chmod +x .tools/luau
fi
PYTHONPATH=src "$py" -m animgen check
