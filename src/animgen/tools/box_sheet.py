"""不开 Studio 的预览联系表：FK 出每帧的 R15 方块位置，交给 scripts/box_sheet.py 在 Blender 里渲染。

用来在截帧之前先筛一遍（动作对不对、有没有跪下、手到没到位）；体型差异、皮肤和特效仍以 Studio 截帧为准。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .. import r15
from ..datatypes import Candidate
from . import motion_ops as mo
from .mixamo import REPO, find_blender


def sample_frames(n: int, count: int) -> list[int]:
    return sorted({round(i * (n - 1) / max(1, count - 1)) for i in range(count)})


def render(cands: list[Candidate], out_dir: Path, count: int = 12, blender: str | None = None) -> dict[str, Path]:
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    sheets, res = [], {}
    for c in cands:
        png = out_dir / f"{c.id}.png"
        sheets.append({"out": str(png), "frames": [mo.fk_frame(c, f) for f in sample_frames(c.frames, count)]})
        res[c.id] = png
    job = out_dir / "job.json"
    job.write_text(json.dumps({"sheets": sheets, "sizes": r15.PART_SIZES, "ground": mo.ground_y()}), encoding="utf-8")
    p = subprocess.run([find_blender(blender), "-b", "--factory-startup", "--python-exit-code", "1", "-P",
                        str(REPO / "scripts" / "box_sheet.py"), "--", str(job)], capture_output=True, text=True)
    if p.returncode or not all(x.exists() for x in res.values()):
        raise RuntimeError(f"方块人联系表渲染失败：{(p.stderr or p.stdout)[-800:]}")
    job.unlink()
    return res
