"""不开 Studio 的截帧：同样的体型、同样的机位，用 Blender 离线渲染。写动作、评审、返工在没有 Studio 的机器（云端）上都能跑。

姿势来自 tools/bodies.py，和 Studio 播放时的贴地、接触对齐一致（误差见 tests/data/studio_bodies.json 的对照）。
和 Studio 截图的差别：没有皮肤、脸和衣服，左肢蓝、右肢橙，脸只是一个黑块。
特效也能离线看（offline_fx.py）。marker 回调、脚滑实测和发布都要真的 Studio，这里一律报错，不出假结果。
"""

from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import bodies
from . import motion_ops as mo
from .mixamo import blender_cmd
from .studio import CAPTURE_CAM, CAPTURE_FOV_DEG, StudioClient, View, camera_scale

SIZE = (1280, 720)
NEED_STUDIO = "这一步要真的 Roblox Studio，这台机器用的是离线渲染（[studio] client）。到装了 Studio 的 Mac 上接着做：见 animgen-auto skill 的“换到 Mac”"


class OfflineStudio(StudioClient):
    def __init__(self, settings: dict[str, Any] | None = None):
        self.settings = settings or {}
        self._cands: dict[str, Candidate] = {}

    def generate_animation(self, text: str, cid: str) -> Candidate:
        raise NotImplementedError("离线渲染不生成动画")

    def build_keyframe_sequence(self, cand: Candidate, markers: list[dict[str, Any]] | None = None) -> str:
        tid = f"offline://{cand.id}/{uuid.uuid4().hex[:8]}"
        self._cands[tid] = cand
        return tid

    def capture(self, temp_id: str, names: list[str], out_dir: Path, n_frames: int = 6, loop: bool = False, *,
                times: list[float] | None = None, trace: dict | None = None, side: bool = False,
                view: View | None = None) -> dict[str, list[str]]:
        cand = self._cands[temp_id]
        out_dir = Path(out_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        length = (cand.frames - 1) / cand.fps
        requested = times if times is not None else [length * i / (n_frames if loop else max(1, n_frames - 1)) for i in range(n_frames)]
        frames = [min(cand.frames - 1, max(0, round(t * cand.fps))) for t in requested]
        cam, look = view or CAPTURE_CAM["loop" if side or loop else "clip"]
        shots, res = [], {}
        for body in names:
            sizes, ground, shapes, poses = _body(cand, body, frames)
            k = camera_scale(*_box(sizes, poses[0], ground))
            paths = [out_dir / f"{body}_{i:02d}.png" for i in range(len(frames))]
            for p in paths:
                p.unlink(missing_ok=True)
            shots.append({"sizes": sizes, "ground": ground, "shapes": shapes, "fov_deg": CAPTURE_FOV_DEG, "size": SIZE,
                          "eye": [k * v for v in cam], "look": [k * v for v in look],
                          "frames": [{"out": str(p), "parts": parts} for p, parts in zip(paths, poses)]})
            res[body] = [str(p) for p in paths]
            if trace is not None:
                trace[body] = {"mode": "offline", "length_s": length, "requested_s": requested,
                               "track_s": [f / cand.fps for f in frames], "camera": shots[-1]["eye"], "look_at": shots[-1]["look"]}
        job = out_dir / "job.json"
        job.write_text(json.dumps({"shots": shots}), encoding="utf-8")
        p = subprocess.run(blender_cmd("box_sheet.py", [str(job)], self.settings.get("blender")), capture_output=True, text=True)
        if p.returncode or not all(Path(x).exists() for r in res.values() for x in r):
            raise RuntimeError(f"离线截帧失败：{(p.stderr or p.stdout)[-800:]}")
        job.unlink()
        return res

    def _need_studio(self, *_: Any, **__: Any) -> Any:
        raise RuntimeError(NEED_STUDIO)

    def preview_vfx(self, temp_id: str, plan: dict[str, Any], bodies: list[str], elements: list[str], out_dir: Path,
                    shot_frames: list[int], fps: int, views: tuple[str, ...] = ("front",)) -> dict[str, Any]:
        from . import offline_fx

        return offline_fx.preview(self._cands[temp_id], plan, bodies, elements, out_dir, shot_frames, views, self.settings)

    procedural_check = locomotion_check = publish_animation = install_viewer = _need_studio


def _body(cand: Candidate, body: str, frames: list[int]) -> tuple[dict, float, dict, list[dict]]:
    if body == "Block":
        return dict(r15.PART_SIZES), mo.ground_y(), {}, [mo.fk_frame(cand, f) for f in frames]
    if body not in bodies.NAMES:
        raise ValueError(f"离线渲染没有体型 {body} 的数据，可用：Block、{'、'.join(bodies.NAMES)}")
    d = bodies.load(body)
    shapes = {p: {"around": 12, "verts": bodies.surface(body, p)} for p in d["outline"]}
    return d["sizes"], bodies.ground(body), shapes, bodies.fit(cand, body, frames)


def _box(sizes: dict, parts: dict, ground: float) -> tuple[float, float]:
    """角色的高和宽（Studio 的 GetBoundingBox：高、水平两个方向里大的那个）。"""
    lo, hi = [9e9] * 3, [-9e9] * 3
    for name, (R, p) in parts.items():
        s = sizes.get(name)
        if s and name != "HumanoidRootPart":
            for i in range(3):
                h = sum(abs(R[i][j]) * s[j] / 2 for j in range(3))
                lo[i], hi[i] = min(lo[i], p[i] - h), max(hi[i], p[i] + h)
    return hi[1] - min(lo[1], ground), max(hi[0] - lo[0], hi[2] - lo[2])
