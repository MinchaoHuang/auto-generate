"""Mixamo 动作 → R15 Candidate。

MVP 第 1 步的动作来源（Studio 的 generate_animation 对外部 MCP 客户端不可用，见立项书）。
流程：
  1. 动画师 / Max 手动从 Mixamo 下载 FBX（Y Bot，FBX Binary，With Skin，30 fps）放进 library/mixamo_raw/
  2. `blender -b -P scripts/mixamo_dump.py -- in.fbx out.json` 导出每帧骨骼世界旋转
  3. 本模块把骨骼旋转换算成 R15 各关节的局部旋转（KeyframeSequence 的 Pose.CFrame）

license：Mixamo 动作可以用在商业游戏里，但原始文件能否再分发 FAQ 没写明，
所以原始 FBX 和换算出的 JSON 都放在 library/mixamo_raw/（不进 git），也不放到会公开的地方。

重定向方法（只用旋转，不依赖两套骨架的骨骼长度）：
  - 先从静止姿势（T-pose）算出 Mixamo 世界坐标 → Roblox 世界坐标（Y 朝上，角色面朝 -Z，右手在 +X）。
  - 每块骨骼相对静止姿势的世界旋转增量 D_t = G_t · G_rest^T。
  - R15 默认 rig 所有部件静止时旋转都是单位阵、关节 Attachment 也是单位阵（2026-12-17 在 Studio 0.751 实测），
    手臂下垂；先把 R15 的四肢转到和 Mixamo 静止姿势同方向，得到 T(p)，再令 W_t(p) = D_t · T(p)。
  - 关节局部旋转 = W(父)^T · W(子)。根位移按髋高比例缩放。
R15 没有脊柱中段、脖子和手指：UpperTorso 取 Spine2，Head 取 Head，手指丢掉。
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path
from typing import Any

from animgen import r15
from animgen.datatypes import Candidate

M3 = list[list[float]]
V3 = list[float]

# R15 部件 → Mixamo 骨骼（去掉 mixamorig: 前缀后的名字）
BONE_MAP: dict[str, str] = {
    "LowerTorso": "Hips",
    "UpperTorso": "Spine2",
    "Head": "Head",
    "LeftUpperArm": "LeftArm",
    "LeftLowerArm": "LeftForeArm",
    "LeftHand": "LeftHand",
    "RightUpperArm": "RightArm",
    "RightLowerArm": "RightForeArm",
    "RightHand": "RightHand",
    "LeftUpperLeg": "LeftUpLeg",
    "LeftLowerLeg": "LeftLeg",
    "LeftFoot": "LeftFoot",
    "RightUpperLeg": "RightUpLeg",
    "RightLowerLeg": "RightLeg",
    "RightFoot": "RightFoot",
}

# 四肢：用 (骨骼, 下一节骨骼) 的方向和 R15 静止方向（下垂）对齐，算 T(p)
LIMB_DIR: dict[str, tuple[str, str]] = {
    "LeftUpperArm": ("LeftArm", "LeftForeArm"),
    "LeftLowerArm": ("LeftForeArm", "LeftHand"),
    "LeftHand": ("LeftForeArm", "LeftHand"),  # 手跟前臂同向
    "RightUpperArm": ("RightArm", "RightForeArm"),
    "RightLowerArm": ("RightForeArm", "RightHand"),
    "RightHand": ("RightForeArm", "RightHand"),
    "LeftUpperLeg": ("LeftUpLeg", "LeftLeg"),
    "LeftLowerLeg": ("LeftLeg", "LeftFoot"),
    "RightUpperLeg": ("RightUpLeg", "RightLeg"),
    "RightLowerLeg": ("RightLeg", "RightFoot"),
}

# Kimodo SOMA 骨架（somaskel77）→ R15。npz 的静止姿势是标准 T-pose，和 Mixamo 一样可以用同一套换算。
# R15 没有脊柱中段：UpperTorso 取 Chest（LowerTorso→UpperTorso 的相对旋转包含 Spine1/Spine2/Chest 三节的弯曲）。
SOMA_BONE_MAP: dict[str, str] = {
    "LowerTorso": "Hips",
    "UpperTorso": "Chest",
    "Head": "Head",
    "LeftUpperArm": "LeftArm",
    "LeftLowerArm": "LeftForeArm",
    "LeftHand": "LeftHand",
    "RightUpperArm": "RightArm",
    "RightLowerArm": "RightForeArm",
    "RightHand": "RightHand",
    "LeftUpperLeg": "LeftLeg",
    "LeftLowerLeg": "LeftShin",
    "LeftFoot": "LeftFoot",
    "RightUpperLeg": "RightLeg",
    "RightLowerLeg": "RightShin",
    "RightFoot": "RightFoot",
}
SOMA_LIMB_DIR: dict[str, tuple[str, str]] = {
    "LeftUpperArm": ("LeftArm", "LeftForeArm"),
    "LeftLowerArm": ("LeftForeArm", "LeftHand"),
    "LeftHand": ("LeftForeArm", "LeftHand"),
    "RightUpperArm": ("RightArm", "RightForeArm"),
    "RightLowerArm": ("RightForeArm", "RightHand"),
    "RightHand": ("RightForeArm", "RightHand"),
    "LeftUpperLeg": ("LeftLeg", "LeftShin"),
    "LeftLowerLeg": ("LeftShin", "LeftFoot"),
    "RightUpperLeg": ("RightLeg", "RightShin"),
    "RightLowerLeg": ("RightShin", "RightFoot"),
}
RIGS = {"mixamo": (BONE_MAP, LIMB_DIR), "soma": (SOMA_BONE_MAP, SOMA_LIMB_DIR)}

# R15 默认 rig（BodyTypeScale 0）里 LowerTorso 中心离地高度，stud（Studio 实测 3.192 - 0.8）
R15_HIP_HEIGHT = 2.392


# ---------------------------------------------------------------- 3×3 小工具（不引 numpy）
def mul(a: M3, b: M3) -> M3:
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def tr(a: M3) -> M3:
    return [[a[j][i] for j in range(3)] for i in range(3)]


def mv(a: M3, v: V3) -> V3:
    return [sum(a[i][k] * v[k] for k in range(3)) for i in range(3)]


def sub(a: V3, b: V3) -> V3:
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def norm(v: V3) -> V3:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def cross(a: V3, b: V3) -> V3:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def dot(a: V3, b: V3) -> float:
    return sum(x * y for x, y in zip(a, b))


I3: M3 = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def align(a: V3, b: V3) -> M3:
    """把单位向量 a 转到 b 的最小旋转（Rodrigues）。"""
    a, b = norm(a), norm(b)
    v = cross(a, b)
    c = dot(a, b)
    if c < -0.999999:  # 反向：绕任一垂直轴转 180°
        axis = norm(cross(a, [1.0, 0.0, 0.0] if abs(a[0]) < 0.9 else [0.0, 1.0, 0.0]))
        x, y, z = axis
        return [[2 * x * x - 1, 2 * x * y, 2 * x * z], [2 * x * y, 2 * y * y - 1, 2 * y * z],
                [2 * x * z, 2 * y * z, 2 * z * z - 1]]
    k = 1.0 / (1.0 + c)
    vx = [[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]
    vx2 = mul(vx, vx)
    return [[I3[i][j] + vx[i][j] + k * vx2[i][j] for j in range(3)] for i in range(3)]


def euler_xyz(m: M3) -> V3:
    """矩阵 → (rx, ry, rz)，满足 m = Rx·Ry·Rz，和 Roblox CFrame.Angles(rx, ry, rz) 一致。"""
    sy = max(-1.0, min(1.0, m[0][2]))
    ry = math.asin(sy)
    if abs(sy) < 0.99999:
        rx = math.atan2(-m[1][2], m[2][2])
        rz = math.atan2(-m[0][1], m[0][0])
    else:  # 万向锁
        rx = math.atan2(m[2][1], m[1][1])
        rz = 0.0
    return [rx, ry, rz]


def angles_to_m(rx: float, ry: float, rz: float) -> M3:
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    Rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    Ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    Rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    return mul(mul(Rx, Ry), Rz)


# ---------------------------------------------------------------- 重定向
def _world_basis(rest: dict[str, Any]) -> M3:
    """Mixamo 世界坐标 → Roblox 世界坐标的旋转 C（行是 Roblox 的 x/y/z 轴在 Mixamo 世界里的方向）。"""
    up = norm(sub(rest["Head"]["head"], rest["Hips"]["head"]))
    # 头不一定在胯正上方（Kimodo 的头靠前 2.7°），直接用会让往前走的人越走越高：贴近哪根坐标轴就用那根轴
    i = max(range(3), key=lambda k: abs(up[k]))
    if abs(up[i]) > 0.94:  # 20° 以内
        up = [math.copysign(1.0, up[i]) if k == i else 0.0 for k in range(3)]
    left = sub(rest["LeftArm"]["head"], rest["RightArm"]["head"])
    left = norm(sub(left, [up[i] * dot(left, up) for i in range(3)]))
    right = [-x for x in left]
    back = cross(right, up)  # Roblox：x=右，y=上，z=后（角色面朝 -Z）
    return [right, up, back]


def dump_to_candidate(dump: dict[str, Any], cid: str, fps: int = 30, max_frames: int | None = None,
                      rig: str = "mixamo") -> Candidate:
    """骨骼世界旋转 dump（scripts/mixamo_dump.py 或 scripts/kimodo_tools.py 的输出）→ R15 Candidate。"""
    bone_map, limb_dir = RIGS[rig]
    rest, anim = dump["rest"], dump["anim"]
    missing = [b for b in bone_map.values() if b not in rest]
    if missing:
        raise ValueError(f"{dump.get('source')}: 不是标准 {rig} 骨架，缺少 {missing}")
    C = _world_basis(rest)
    Ct = tr(C)

    def to_rbx(m: M3) -> M3:
        return mul(mul(C, m), Ct)

    # T(p)：R15 部件在“对齐到 Mixamo 静止姿势”时的世界旋转
    T: dict[str, M3] = {}
    for part in bone_map:
        if part in limb_dir:
            a, b = limb_dir[part]
            d = mv(C, sub(rest[b]["head"], rest[a]["head"]))
            T[part] = align([0.0, -1.0, 0.0], d)
        else:
            T[part] = I3

    rest_rbx = {p: to_rbx(rest[b]["mat"]) for p, b in bone_map.items()}

    # 髋高：Hips 到静止姿势最低的脚（脚趾末端）的高度
    ground = min(mv(C, rest[b]["head"])[1] for b in ("LeftToeBase", "RightToeBase", "LeftFoot", "RightFoot") if b in rest)
    hips_rest = mv(C, rest["Hips"]["head"])
    scale = R15_HIP_HEIGHT / max(1e-6, hips_rest[1] - ground)

    n = dump["frames"] if max_frames is None else min(dump["frames"], max_frames)
    rotations: dict[str, list[V3]] = {j: [] for j in r15.JOINTS}
    root: list[V3] = []
    feet: dict[str, list[V3]] = {f: [] for f in r15.FEET}
    hips0 = mv(C, anim["Hips"][0]["head"])

    for f in range(n):
        W: dict[str, M3] = {"HumanoidRootPart": I3}
        for part, bone in bone_map.items():
            D = mul(to_rbx(anim[bone][f]["mat"]), tr(rest_rbx[part]))
            W[part] = mul(D, T[part])
        for j in r15.JOINTS:
            parent = r15.PARENT[j]
            rotations[j].append([round(x, 5) for x in euler_xyz(mul(tr(W[parent]), W[j]))])
        h = mv(C, anim["Hips"][f]["head"])
        # 水平位移相对第 0 帧，垂直位移相对静止姿势
        root.append([round((h[0] - hips0[0]) * scale, 4), round((h[1] - hips_rest[1]) * scale, 4),
                     round((h[2] - hips0[2]) * scale, 4)])
        for foot in r15.FEET:
            p = mv(C, anim[foot][f]["head"])
            feet[foot].append([round(p[0] * scale, 4), round((p[1] - ground) * scale, 4), round(p[2] * scale, 4)])

    src_key = "mixamo_file" if rig == "mixamo" else "source_file"
    return Candidate(id=cid, source="mixamo" if rig == "mixamo" else "kimodo", rig="R15", fps=fps, frames=n,
                     rotations=rotations, root=root, foot_pos=feet,
                     meta={src_key: dump.get("source"), "src_fps": dump.get("fps"), "scale": round(scale, 4)})


# ---------------------------------------------------------------- 本地动作库
BLENDER_CANDIDATES = ["/Applications/Blender.app/Contents/MacOS/Blender", "blender"]
REPO = Path(__file__).resolve().parents[3]


def find_blender(explicit: str | None = None) -> str:
    import shutil

    for b in ([explicit] if explicit else []) + BLENDER_CANDIDATES:
        if b and (Path(b).exists() or shutil.which(b)):
            return b
    raise RuntimeError("找不到 Blender，Mac 上装在 /Applications/Blender.app 或在配置里写 blender 路径")


def blender_cmd(script: str, args: list[str], explicit: str | None = None) -> list[str]:
    """用 Blender 无界面跑 scripts/ 下脚本的命令行。没装 Blender 时用装了 bpy 包的 Python（云端没有 Blender，见 SETUP.md 4.6）。"""
    path = str(REPO / "scripts" / script)
    try:
        return [find_blender(explicit), "-b", "--factory-startup", "--python-exit-code", "1", "-P", path, "--", *args]
    except RuntimeError as e:
        py = bpy_python()
        if py:
            return [py, path, "--", *args]
        raise RuntimeError(f"{e}；没有 Blender 的机器运行 bash scripts/setup_offline.sh") from None


def bpy_python() -> str | None:
    import importlib.util
    import sys

    if importlib.util.find_spec("bpy"):
        return sys.executable
    venv = REPO / ".venv-bpy" / "bin" / "python"
    return str(venv) if venv.exists() else None


def convert_fbx(fbx: Path, out_json: Path, blender: str | None = None) -> Path:
    cmd = blender_cmd("mixamo_dump.py", [str(fbx), str(out_json)], blender)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out_json.exists():
        raise RuntimeError(f"Blender 转换失败：{fbx.name}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return out_json


def tokens(s: str) -> set[str]:
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s).lower()
    # 纯数字（01、1h 里的 1）不参与匹配，否则 mvp1 这种 clip 名会误中
    return {w for w in re.findall(r"[a-z]+", s) if len(w) >= 2} | set(re.findall(r"[\u4e00-\u9fff]{2}", s))


class MixamoLibrary:
    """library/mixamo_raw/ 下的 FBX 和换算缓存。

    tags.json（可选，也不进 git）：{"Hook Punch.fbx": ["出拳", "勾拳", "punch", "combat"]}
    检索用文件名 + 标签的关键词重合度；以后换成向量检索或让 planner 直接点名。
    """

    def __init__(self, root: Path, blender: str | None = None):
        self.root = Path(root)
        self.cache = self.root / "_cache"
        self.blender = blender

    def files(self) -> list[Path]:
        return sorted(p for p in self.root.glob("*.fbx"))

    def tags(self) -> dict[str, list[str]]:
        p = self.root / "tags.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def dump(self, fbx: Path) -> dict[str, Any]:
        self.cache.mkdir(parents=True, exist_ok=True)
        out = self.cache / (fbx.stem + ".json")
        if not out.exists() or out.stat().st_mtime < fbx.stat().st_mtime:
            convert_fbx(fbx, out, self.blender)
        return json.loads(out.read_text())

    def search(self, query: str, k: int) -> list[tuple[float, Path]]:
        q = tokens(query)
        tags = self.tags()
        scored = []
        for f in self.files():
            t = tokens(f.stem) | {w for tag in tags.get(f.name, []) for w in tokens(tag)} | set(tags.get(f.name, []))
            # 词干粗匹配：cheer ~ cheering，punch ~ punching
            hit = {w for w in q if any(w == x or (min(len(w), len(x)) >= 4 and (x.startswith(w) or w.startswith(x)))
                                       for x in t)}
            s = len(hit) / max(1, len(q))
            scored.append((s, f))
        scored.sort(key=lambda x: (-x[0], x[1].name))
        return [x for x in scored if x[0] > 0][:k]
