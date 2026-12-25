"""本地场景的几何验收。与玩法检查分开记录。"""
import json

from animgen.playtest import require
from animgen.tools.studio import LUAU_DIR

LIMITS = {"gear": 125, "stage": 1500, "warden": 200, "shard": 65}


def verify(models, names):
    for key in names:
        row = models.get(key)
        require(row and 0 < row["parts"] <= LIMITS[key], f"{key} 缺失或零件超出预算 {LIMITS[key]}")
        require(row["invalid"] == 0, f"{key} 有错误的固定、焊接或碰撞属性")
        require(row["colliders"] == (33 if key == "stage" else 0), f"{key} 碰撞体数量发生变化")
        if key == "gear":
            require(row["welds"] == row["parts"] and row["mounts"] == 12 and row["bracers"] == 2,
                    "装备挂接不完整")
        if key in ("warden", "shard"):
            require(row["bottom"] > 0, f"{key} 的包围盒触地")


def inspect(playback, label, *names):
    code = (LUAU_DIR / "TrialInspect.luau").read_text()
    data = json.loads(playback.m.luau(code, "Client"))
    playback.log.setdefault("models", {})[label] = data
    verify(data, names)
    return data
