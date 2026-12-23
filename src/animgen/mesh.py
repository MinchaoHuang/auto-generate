"""Validate a mesh recipe and publish only a complete, round-tripped Blender build."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from animgen.config import Config, REPO_ROOT
from animgen.tools.mixamo import find_blender
from animgen.assembly import apply_patch, validate

EXAMPLE = REPO_ROOT / "library/props/solstice.json"
LIMITS = {"shaft": (1.5, 3), "span": (.93, 1.28), "crown": (.9, 1.6),
          "tips": (.22, 1.5), "rays": (6, 16), "triangle_budget": (1, 50000)}


def prepare(spec: dict, style: str | None = None) -> dict:
    if isinstance(spec, dict) and spec.get("kind") == "assembly":
        if style is not None:
            raise ValueError("assembly 使用 materials，请不要传入 --style")
        return validate(spec)
    fields = {"id", "style", *LIMITS}
    if not isinstance(spec, dict) or set(spec) - {"palette"} != fields:
        raise ValueError(f"长杖参数应为 {sorted(fields)}")
    if not isinstance(spec["id"], str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", spec["id"]):
        raise ValueError("id 限 40 位字母、数字或下划线，以字母开头")
    for key, (lo, hi) in LIMITS.items():
        value = spec[key]
        types = (int,) if key in ("rays", "triangle_budget") else (int, float)
        if type(value) not in types or not lo <= value <= hi:
            raise ValueError(f"{key} 超出范围或类型错误 [{lo}, {hi}]")
    name = spec["style"] if style is None else style
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("配色名称无效")
    if style is None and "palette" in spec:
        palette = spec["palette"]
        if (not isinstance(palette, dict) or set(palette) != {"metal", "trim", "glow", "ember"}
                or not all(isinstance(c, str) and re.fullmatch("#[0-9A-Fa-f]{6}", c)
                           for c in palette.values())):
            raise ValueError("配方中的 palette 需要四个 #RRGGBB 色值")
    else:
        from animgen.trial import style_palette
        palette = style_palette(name)
    return {**spec, "style": name, "palette": palette}


def build(cfg: Config, path: Path, out: Path | None = None,
          style: str | None = None, render: bool = True, patch: Path | None = None) -> dict:
    recipe = prepare(json.loads(path.read_text()), style)
    if patch is not None:
        recipe = apply_patch(recipe, json.loads(patch.read_text()))
    blender = find_blender(cfg.generators.get("mixamo", {}).get("blender"))
    assembly = recipe.get("kind") == "assembly"
    name = recipe["id"] if assembly else f"{recipe['id']}-{recipe['style']}"
    stem = "asset" if assembly else "staff"
    dest = (out or cfg.resolve("out_dir") / "mesh" / name).absolute()
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError(f"保留已有文件，请用 --out 指向空目录：{dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp) / "asset"
        stage.mkdir()
        (stage/"recipe.json").write_text(json.dumps(recipe, indent=2) + "\n")
        cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P",
               str(REPO_ROOT/"scripts"/"mesh_blender.py"), "--", str(stage)]
        if not render:
            cmd.append("--no-render")
        try:
            result = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    timeout=300)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Blender 构建超过 300 秒") from exc
        expected = [f"{stem}.blend", f"{stem}.glb", "report.json"]
        if render:
            expected.extend(["preview.png", "detail.png"])
        if result.returncode or not all((stage/p).is_file() and (stage/p).stat().st_size for p in expected):
            raise RuntimeError(f"Blender 构建未通过\n{result.stdout[-2400:]}")
        report = json.loads((stage/"report.json").read_text())
        if report.get("glb_round_trip") is not True or report.get("id") != recipe["id"]:
            raise RuntimeError("GLB 回读报告不匹配")
        stage.replace(dest)
    return {"out": str(dest), **report, "materials": sorted(report["materials"])}
