"""不开 Studio 时自查用：把 R15 候选按默认 rig 尺寸做 FK，画正面和侧面的方块小人联系表（PNG）。

用途：在 3090 PC 上生成完、同步给 Mac 跑 Studio 之前，先看重定向方向对不对、姿势像不像。
不能代替 Studio 截帧（没有体型差异、没有网格穿插），评审仍以 animgen preview 的截帧为准。
需要 Pillow（Kimodo 的 venv 里有）。

用法：
  PYTHONPATH=src python scripts/r15_sketch.py <spec.json> <out.png> [--seed N] [--frames 8] [--raw]
      按 spec 出候选（router_hint 的生成器，读已有 run），conform 之后画；--raw 画 conform 之前的
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from animgen import r15
from animgen.config import DEFAULT_CONFIG, load_config
from animgen.datatypes import MotionSpec
from animgen.tools.generators import make_generators
from animgen.tools.hard_check import load_pose
from animgen.tools.motion_ops import conform, fk_frame, ground_y, mv

COLORS = {"Torso": (90, 120, 200), "Head": (230, 190, 120), "Left": (200, 80, 80), "Right": (80, 170, 90)}


def color(part: str):
    for k, c in COLORS.items():
        if k in part:
            return c
    return (150, 150, 150)


def draw_pose(d: ImageDraw.ImageDraw, parts, ox: float, oy: float, s: float, view: str) -> None:
    # view: front（看角色正面：屏幕 x = -世界 x，因为角色面朝 -Z）| side（从角色左侧看：屏幕 x = 世界 z）
    order = sorted(parts, key=lambda p: (parts[p][1][2] if view == "front" else -parts[p][1][0]))
    for p in order:
        if p == "HumanoidRootPart":
            continue
        rot, pos = parts[p]
        hx, hy, hz = (v / 2 for v in r15.PART_SIZES[p])
        if view == "front":
            corners = [(sx * hx, sy * hy, 0) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        else:
            corners = [(0, sy * hy, sz * hz) for sy, sz in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
        pts = []
        for c in corners:
            w = [pos[i] + mv(rot, list(c))[i] for i in range(3)]
            x = -w[0] if view == "front" else w[2]
            pts.append((ox + x * s, oy - (w[1] - ground_y()) * s))
        d.polygon(pts, fill=color(p), outline=(30, 30, 30))


def sheet(cands, out: Path, n_frames: int) -> None:
    cw, ch, s = 150, 190, 22
    W = cw * n_frames
    img = Image.new("RGB", (W, ch * 2 * len(cands) + 4), (245, 245, 245))
    d = ImageDraw.Draw(img)
    for r, c in enumerate(cands):
        idx = [round(i * (c.frames - 1) / (n_frames - 1)) for i in range(n_frames)]
        for k, f in enumerate(idx):
            parts = fk_frame(c, f)
            for v, view in enumerate(("front", "side")):
                y0 = (2 * r + v) * ch
                d.line([(k * cw + 10, y0 + ch - 15), (k * cw + cw - 10, y0 + ch - 15)], fill=(180, 180, 180))
                draw_pose(d, parts, k * cw + cw / 2, y0 + ch - 15, s, view)
                d.text((k * cw + 4, y0 + 2), f"{c.id[-6:]} f{f} {view}", fill=(0, 0, 0))
    img.save(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--frames", type=int, default=8)
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    spec = MotionSpec.from_dict(json.loads(Path(a.spec).read_text(encoding="utf-8")))
    gens = make_generators({**cfg.generators, "enabled": [spec.router_hint]}, None)
    cands = gens[spec.router_hint].generate(spec, spec.n_candidates, seed=a.seed)
    if not a.raw:
        poses = {}
        for k, name in (("start", spec.start_pose), ("end", spec.end_pose)):
            if name:
                poses[k], poses[k + "_root"] = load_pose(cfg.resolve("library_dir"), name, with_root=True)
        cands = [conform(c, spec, poses) for c in cands]
    sheet(cands, Path(a.out), a.frames)
    print(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
