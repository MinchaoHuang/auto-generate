"""游戏运行时（AnimgenPlayer、VfxRuntime、FxKit）在假 Roblox 环境里实跑：重播不叠特效、循环、位移。
需要官方 luau 命令行（https://github.com/luau-lang/luau/releases，MIT），在 PATH、.tools/ 里或用环境变量 LUAU 指定；没有就跳过。
假环境验证不了引擎自己的行为（Stopped 的时机、网络同步），那些要在 Studio 的 playtest 里看。"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from animgen.config import REPO_ROOT
from animgen.tools import delivery
from animgen.tools.offline_fx import find_luau

try:
    LUAU = find_luau(os.environ.get("LUAU"))
except RuntimeError:
    LUAU = None
MODULES = {"FxKit": "library/vfx_templates/FxKit.luau", "CameraImpulse": "library/vfx_templates/camera_impulse.luau",
           "PostFx": "library/vfx_templates/post_fx.luau",
           "VfxRuntime": "studio/src/VfxRuntime.luau", "AnimgenPlayer": "studio/src/AnimgenPlayer.luau"}


class PlayerRuntimeTest(unittest.TestCase):
    @unittest.skipUnless(LUAU, "没有 luau 命令行")
    def test_runtime(self):
        mods = "\n".join(f"local {n} = (function()\n{(REPO_ROOT / p).read_text(encoding='utf-8')}\nend)()"
                         for n, p in MODULES.items())
        src = (REPO_ROOT / "tests/data/player_runtime.luau").read_text(encoding="utf-8").replace("--MODULES--", mods)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.luau"
            f.write_text(src, encoding="utf-8")
            r = subprocess.run([LUAU, str(f)], capture_output=True, text=True, timeout=60)
        lines = r.stdout.splitlines()
        self.assertEqual((r.returncode, [x for x in lines if not x.startswith("ok ")]), (0, []), r.stderr)
        self.assertEqual(len(lines), src.count("\nfunction tests."))


class TravelExportTest(unittest.TestCase):
    def test_travel_path(self):
        root = [[0, 0, 0], [0.1, 0.5, -1.23456], [0, 0, -3]]
        self.assertEqual(delivery.travel_path({"root": root}), [[0, 0], [0.1, -1.235], [0, -3]])
        # 只有上下动的、循环的不导出；循环没做成的按一次性动作处理
        self.assertIsNone(delivery.travel_path({"root": [[0, 0, 0], [0.1, -2, 0.1]]}))
        loop = {"period_s": 1.2, "speed": 3.7}
        self.assertIsNone(delivery.travel_path({"root": root, "meta": {"loop": loop}}))
        self.assertIsNotNone(delivery.travel_path({"root": root, "meta": {"loop": {"error": "x"}}}))
        self.assertEqual(delivery.loop_info({"loop": loop}), {"period_s": 1.2, "natural_speed": 3.7, "in_place": True})

    def test_travelling_clip_in_library(self):
        sel = json.loads((REPO_ROOT / "library/selected/c1_shoulder_charge.json").read_text(encoding="utf-8"))
        path = delivery.travel_path(sel["candidate"])
        self.assertEqual(len(path), sel["candidate"]["frames"])
        self.assertLess(path[-1][1], -2)  # 往前（-Z）冲


if __name__ == "__main__":
    unittest.main()
