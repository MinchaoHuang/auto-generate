"""不开 Studio 看特效：用 luau 命令行跑**真的**特效模板（library/vfx_templates/）和 VfxRuntime，假的只有 Roblox API
（studio/offline/RobloxShim.luau），逐帧推进后把要画的东西交给 scripts/fx_render.py 画图。机位、体型、贴地和 Studio 预览一致。

形状层（弧刃、拖尾、电弧、碎块、硬壳、实体、灯）的位置、大小、时刻和 Studio 相同；粒子贴图、材质、光照、泛光是近似的。
轮廓光、后期、声音、镜头冲击不画，在返回的 warnings 里说明。定稿和打分仍以 Studio 截图为准。
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from ..config import REPO_ROOT
from ..datatypes import Candidate
from .mixamo import REPO, blender_cmd
from .studio import CAPTURE_FOV_DEG, vfx_view

SIZE = (1200, 800)  # 和特效联系表的裁剪范围（高的 1.5 倍宽）一样，不浪费


def find_luau(explicit: str | None = None) -> str:
    """luau 命令行（MIT）：配置 [studio] luau、PATH、或 scripts/setup_offline.sh 装在仓库里的那份。"""
    for p in (explicit, shutil.which("luau"), str(REPO_ROOT / ".tools" / "luau")):
        if p and Path(p).exists():
            return p
    raise RuntimeError("离线特效预览要用 luau 命令行：Linux 运行 bash scripts/setup_offline.sh，Mac 运行 brew install luau")


def _inline(path: Path) -> str:
    return "(function()\n" + path.read_text(encoding="utf-8").replace("--!strict", "") + "\nend)()"


def program(plan: dict[str, Any], job: dict[str, Any]) -> str:
    """拼成一个能直接跑的 luau 文件。"""
    from ..steps import _to_luau

    tdir, src = REPO_ROOT / "library" / "vfx_templates", REPO_ROOT / "studio"
    lines = [f"local Shim = {_inline(src / 'offline' / 'RobloxShim.luau')}", "local T = {}"]
    for name in sorted({e["template"] for e in plan.get("effects", [])}):
        lines.append(f"T['{name}'] = {_inline(tdir / f'{name}.luau')}")
    for name, code in plan.get("brushes", {}).items():
        lines.append(f"T['brush_{name}'] = (function() --<<{name}\n{code}\nend)()")
    lines += [f"local V = {{T = T, E = {_inline(tdir / 'Elements.luau')}, K = {_inline(tdir / 'FxKit.luau')}, R = {_inline(src / 'src' / 'VfxRuntime.luau')}}}",
              f"V.plan = {_to_luau({'effects': plan.get('effects', []), 'element': plan.get('element'), 'quality': plan.get('quality')})}",
              f"local drive = {_inline(src / 'offline' / 'FxDriver.luau')}",
              # 姿势是几万个数，写成 Luau 字面量会超常量上限，用字符串带进去
              "local function nums(s) local t = {} for x in s:gmatch('%S+') do t[#t + 1] = tonumber(x) end return t end",
              "local poses, names = {}, {}", f"for n in ('{' '.join(job['poses'][0])}'):gmatch('%S+') do names[#names + 1] = n end"]
    for pose in job["poses"]:
        flat = " ".join(f"{x:.6g}" for c in pose.values() for x in c)
        lines.append(f"do local v, p = nums('{flat}'), {{}} for i, n in names do p[n] = table.move(v, i * 12 - 11, i * 12, 1, {{}}) end poses[#poses + 1] = p end")
    lines += [f"local JOB = {_to_luau({k: v for k, v in job.items() if k != 'poses'})}", "JOB.poses = poses", "drive(Shim, V, JOB)"]
    return "\n".join(lines) + "\n"


def _flat(cf: Any) -> list[float]:
    R, p = cf
    return [*map(float, p), *(float(x) for row in R for x in row)]


def _brush_lines(text: str, code: str) -> str:
    """报错里拼好的大文件的行号换成画笔文件自己的行号。"""
    starts = [(i, m[1]) for i, x in enumerate(code.split("\n"), 1) if (m := re.search(r"--<<(\w+)$", x))]

    def name(m: re.Match) -> str:
        n = int(m[1])
        at = next(((i, b) for i, b in reversed(starts) if i < n <= i + sizes[b] + 1), None)
        return f"画笔 {at[1]} 第 {n - at[0]} 行:" if at else m[0]

    rows = code.split("\n")
    sizes = {b: next(k for k, x in enumerate(rows[i:]) if x == "end)()") for i, b in starts}
    return re.sub(r"[^\s\"：]*run(?:\.luau)?\"?\]?:(\d+):", name, text)


def simulate(plan: dict[str, Any], job: dict[str, Any], luau: str, work: Path, timeout: float | None = None) -> tuple[Path, dict[str, Any]]:
    """跑一种元素 × 体型。返回快照文件（每行一张图）和 {fired, warnings, not_drawn}。"""
    src, scene = work / "run.luau", work / "scene.jsonl"
    code = program(plan, job)
    src.write_text(code, encoding="utf-8")
    try:
        p = subprocess.run([luau, "-O2", str(src)], capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"特效程序离线跑了 {timeout:.0f} 秒还没完，可能有死循环，或每帧算得太多") from None
    tail = [x[1:] for x in p.stdout.splitlines() if x.startswith("#")]
    if p.returncode or not tail:
        raise RuntimeError(f"特效程序离线运行出错：{_brush_lines((p.stderr or p.stdout)[-1500:], code)}")
    info = json.loads(tail[-1])
    info["warnings"] = [_brush_lines(x, code) for x in info["warnings"]]
    if info["error"]:
        raise RuntimeError(f"特效程序离线运行出错：{_brush_lines(info['error'], code)}")
    scene.write_text("\n".join(x[1:] for x in p.stdout.splitlines() if x.startswith("@")), encoding="utf-8")
    return scene, info


def preview(cand: Candidate, plan: dict[str, Any], names: list[str], elements: list[str], out_dir: Path, shot_frames: list[int],
            views: tuple[str, ...] = ("front",), settings: dict[str, Any] | None = None) -> dict[str, Any]:
    from . import offline_studio as off

    settings = settings or {}
    luau = find_luau(settings.get("luau"))
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    want = sorted({min(max(0, int(f)), 10_000) for f in shot_frames})
    shots: dict[str, list[str]] = {}
    fired: dict[str, Any] = {}
    notes: list[str] = []
    jobs: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    posed = {b: off._body(cand, b, list(range(cand.frames))) for b in names}
    with tempfile.TemporaryDirectory() as tmp:
        for el in elements:
            for bi, body in enumerate(names):
                sizes, ground, shapes, poses = posed[body]
                height = off._box(sizes, poses[0], ground)[0]
                cams = {v: dict(zip(("eye", "look"), map(list, vfx_view(plan, height, v)))) for v in (views if bi == 0 else views[:1])}
                rows = [{n: _flat(cf) for n, cf in p.items()} for p in poses]
                work = Path(tmp) / f"{el}_{body}"
                work.mkdir()
                scene, info = simulate(plan, {"fps": cand.fps, "frames": cand.frames, "ground": ground, "element": el, "sizes": {"HumanoidRootPart": [2, 2, 1], **sizes},
                                              "poses": rows, "markers": plan.get("markers", []), "shots": want,
                                              "views": [{"name": v, **c} for v, c in cams.items()]}, luau, work)
                key = f"{el}/{body}"
                fired[key] = info["fired"]
                notes += [n for n in [*info["warnings"], *(f"离线预览不画{x}，要在 Studio 里看" for x in info["not_drawn"])] if n not in notes]
                todo, line = [], 0
                for f in want:
                    for v in cams:
                        p = out_dir / f"{el}_{body}{'' if v == 'front' else '_' + v}_{f:03d}.png"
                        p.unlink(missing_ok=True)
                        shots.setdefault(key if v == "front" else f"{key}/{v}", []).append(str(p))
                        todo.append({"line": line, "out": str(p)})
                        line += 1
                jobs.append(({"scene": str(scene), "size": SIZE, "fov_deg": CAPTURE_FOV_DEG, "ground": ground, "views": cams, "body": {"sizes": sizes, "shapes": shapes},
                              "poses": {str(f): rows[min(f, cand.frames - 1)] for f in want}}, todo))
        _render(jobs, Path(tmp), settings.get("blender"))
    missing = [p for ps in shots.values() for p in ps if not Path(p).exists()]
    if missing:
        raise RuntimeError(f"离线特效图没画出来：{missing[:3]}")
    return {"shots": shots, "fired": fired, "warnings": notes, "mode": "offline"}


def draw_cmd(job: str, blender: str | None = None) -> list[str]:
    """画图只用 numpy：当前 Python 有就用它，没有才借 Blender 自带的。"""
    if importlib.util.find_spec("numpy"):
        return [sys.executable, str(REPO / "scripts" / "fx_render.py"), "--", job]
    return blender_cmd("fx_render.py", [job], blender)


def _render(jobs: list[tuple[dict[str, Any], list[dict[str, Any]]]], tmp: Path, blender: str | None) -> None:
    """几个进程分着画。"""
    n = max(1, min(os.cpu_count() or 1, 8, sum(len(t) for _, t in jobs)))
    procs = []
    for i in range(n):
        for j, (job, todo) in enumerate(jobs):
            mine = todo[i::n]
            if mine:
                f = tmp / f"render_{j}_{i}.json"
                f.write_text(json.dumps({**job, "shots": mine}), encoding="utf-8")
                procs.append((i, f))
    env = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
    lanes = [[f for k, f in procs if k == i] for i in range(n)]
    while any(lanes):
        now = [subprocess.Popen(draw_cmd(str(lane.pop(0)), blender), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
               for lane in lanes if lane]
        logs = [p.communicate()[0] for p in now]
        bad = next((log for p, log in zip(now, logs) if p.returncode), None)
        if bad is not None:
            raise RuntimeError(f"离线特效画图失败：{bad[-1200:]}")
