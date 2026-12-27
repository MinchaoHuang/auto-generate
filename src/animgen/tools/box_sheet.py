"""不开 Studio 的预览联系表：FK 出每帧的 R15 方块位置，交给 scripts/box_sheet.py 在 Blender 里渲染。

用来在截帧之前先筛一遍（动作对不对、有没有跪下、手到没到位）。render_bodies 画真人体型（tools/bodies.py 换算），
手贴身体的动作要看这个。皮肤、衣服和特效仍以 Studio 截帧为准。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .. import r15
from ..datatypes import Candidate
from . import motion_ops as mo
from .mixamo import blender_cmd


def sample_frames(n: int, count: int) -> list[int]:
    return sorted({round(i * (n - 1) / max(1, count - 1)) for i in range(count)})


def render_bodies(cands: list[Candidate], frames: list[int], names: list[str], out_dir: Path, blender: str | None = None,
                  cell_px: int | None = None) -> list[Path]:
    """同样几帧换到真人体型上，每个候选每个体型一张。cands 要是没抽过帧的完整动作。cell_px：姿势图用，每格多宽，人物总在格子中间；不写就固定图宽。"""
    from . import bodies

    sheets = []
    for c, ks in zip(cands, frames):
        for b in names:
            d = bodies.load(b)
            sheets.append({"out": str(Path(out_dir).resolve() / f"{c.id}_{b}.png"), "frames": bodies.fit(c, b, ks), "sizes": {"HumanoidRootPart": [1, 1, 1], **d["sizes"]},
                           "ground": bodies.ground(b), "turns": [-28.0, -90.0, 90.0], **({"width": cell_px * len(ks), "follow": True} if cell_px else {}),
                           "shapes": {p: {"around": 12, "verts": bodies.surface(b, p)} for p in d["outline"]}})
    _run(sheets, Path(out_dir), blender)
    return [Path(s["out"]) for s in sheets]


def render(cands: list[Candidate], out_dir: Path, count: int = 12, blender: str | None = None, cell_px: int | None = None) -> dict[str, Path]:
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    sheets, res = [], {}
    for c in cands:
        png = out_dir / f"{c.id}.png"
        sheets.append({"out": str(png), "frames": [mo.fk_frame(c, f) for f in sample_frames(c.frames, count)],
                       **({"width": cell_px * min(count, c.frames), "follow": True} if cell_px else {})})
        res[c.id] = png
    _run(sheets, out_dir, blender)
    return res


def _run(sheets: list[dict], out_dir: Path, blender: str | None) -> None:
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    for s in sheets:
        Path(s["out"]).unlink(missing_ok=True)
    job = out_dir / "job.json"
    job.write_text(json.dumps({"sheets": sheets, "sizes": r15.PART_SIZES, "ground": mo.ground_y()}), encoding="utf-8")
    p = subprocess.run(blender_cmd("box_sheet.py", [str(job)], blender), capture_output=True, text=True)
    if p.returncode or not all(Path(s["out"]).exists() for s in sheets):
        raise RuntimeError(f"方块人联系表渲染失败：{(p.stderr or p.stdout)[-800:]}")
    job.unlink()
