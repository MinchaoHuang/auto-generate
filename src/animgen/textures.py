"""特效贴图：按 library/vfx_textures/textures.json 画 PNG、体检、上传、生成 FxTextures.luau，以及从描述里读元素和贴图。

  animgen textures [名字...] [--sheet]     画（或重画）贴图，体检，更新 library/vfx_templates/FxTextures.luau（不上传）
  animgen textures --upload                把没传过或改过的图传到 Roblox（要先问过人），资产 id 记在 library/published/textures.json

贴图是自己用代码画的（tools/fx_paint.py），没有第三方素材。粒子和 Beam 不认本地图片（EditableImage 设得进去但不显示，
2026-12-22 实测），所以没上传的贴图在运行时自动退回客户端内置贴图（FxKit.look）。
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from animgen.config import REPO_ROOT, Config

REGISTRY = "published/textures.json"
# 没有这些模式的贴图是静态图；“fps” 表示每粒随机挑一格（0 = 不翻页，只当随机变体）
FLIP = {"bolt": ("Random", 24), "shard": ("Loop", 0), "rock": ("Loop", 0)}

ELEMENT_WORDS = [  # 顺序 = 优先级：先具体后笼统
    ("lightning", ("雷", "闪电", "电击", "电弧", "带电", "lightning", "thunder", "electric")),
    ("ice", ("冰", "霜", "雪", "冻", "ice", "icy", "frost", "snow", "freeze", "frozen")),
    ("fire", ("火", "炎", "焰", "燃烧", "熔岩", "岩浆", "fire", "flame", "burn", "lava", "magma")),
    ("water", ("水", "海浪", "浪", "潮", "water", "wave", "tide", "ocean")),
    ("earth", ("土", "岩", "石", "沙", "大地", "砸地", "震地", "earth", "ground slam", "rock", "stone", "sand")),
    ("air", ("风", "旋风", "气流", "龙卷", "wind", "air", "tornado", "gust")),
]
COLOR_WORDS = {  # 描述里点名的颜色：主色、副色
    ("紫", "purple", "violet"): ([150, 60, 255], [225, 170, 255]),
    ("黑", "暗影", "shadow", "dark"): ([70, 30, 110], [150, 90, 200]),
    ("金", "gold"): ([255, 190, 50], [255, 240, 170]),
    ("粉", "pink"): ([255, 110, 180], [255, 205, 230]),
    ("绿", "毒", "green", "poison"): ([80, 220, 70], [200, 255, 130]),
    ("红", "血", "red", "blood"): ([230, 30, 30], [255, 130, 90]),
    ("蓝", "blue"): ([40, 110, 255], [150, 210, 255]),
    ("白", "圣光", "white", "holy"): ([245, 245, 255], [255, 240, 200]),
}
# 含这些词时里面的字不算元素 / 颜色（“出风头”“现金”“石化”之类以后往这里加）
NOT_WORDS = ("水平", "风格", "威风", "土气", "岩石般", "现金", "金属", "奖金", "红包", "黑客", "水晶", "晶石", "宝石", "矿石", "明白", "空白", "白天", "黑夜", "水准",
             "发泄怒火", "怒火", "火大", "冰箱", "石头剪刀布")


def _has(text: str, words) -> str | None:
    for w in words:
        if w.isascii():
            if re.search(rf"\b{re.escape(w)}(s|es|y|ed|ing|ning)?\b", text):
                return w
        elif w in text:
            return w
    return None


def read_look(text: str, library_dir: Path) -> dict[str, Any]:
    """从一句话描述里读：元素、点名的颜色、库里有没有对得上的特殊贴图（按 textures.json 里 words 匹配）。读不出来就空着。"""
    t = full = (text or "").lower().replace("_", " ")
    for w in NOT_WORDS:
        t = t.replace(w, " ")
    look: dict[str, Any] = {}
    for el, words in ELEMENT_WORDS:
        if _has(t, words):
            look["element"] = el
            break
    for words, (main, accent) in COLOR_WORDS.items():
        if _has(t, words):
            look["colors"] = {"main": main, "accent": accent}
            break
    art = {}
    for name, s in load_specs(library_dir).items():
        if s.get("words") and _has(full, s["words"]):
            art[s["use"]] = name
    if art:
        look["art"] = art
    return look


# ---------------------------------------------------------------- 规格、画图
def load_specs(library_dir: Path) -> dict[str, Any]:
    p = library_dir / "vfx_textures" / "textures.json"
    return json.loads(p.read_text(encoding="utf-8"))["textures"] if p.exists() else {}


def blender_python() -> str:
    """Blender 自带的 Python（有 numpy），直接用比启动 Blender 快。"""
    from animgen.tools.mixamo import find_blender

    b = Path(find_blender())
    roots = [b.resolve().parents[1] / "Resources", b.resolve().parent, Path("/Applications/Blender.app/Contents/Resources")]
    for r in roots:
        hits = sorted(r.glob("*/python/bin/python3*"))
        if hits:
            return str(hits[-1])
    raise SystemExit("找不到 Blender 自带的 Python")


def file_hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def load_registry(library_dir: Path) -> dict[str, Any]:
    p = library_dir / REGISTRY
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"textures": {}}


def textures_module(specs: dict[str, Any], stats: dict[str, Any], reg: dict[str, Any]) -> str:
    from animgen.steps import _to_luau

    table = {}
    for name, s in sorted(specs.items()):
        rec = reg["textures"].get(name, {})
        row: dict[str, Any] = {"id": f"rbxassetid://{rec['asset_id']}" if rec.get("asset_id") else ""}
        g = s.get("grid", 1)
        if s["kind"] != "trail":
            row["scale"] = stats.get(name, {}).get("scale", 1)
            if g > 1:
                mode, fps = FLIP.get(s["kind"], ("OneShot", None))
                row |= {"layout": f"Grid{g}x{g}", "mode": mode}
                if fps is not None:
                    row["fps"] = fps
        table[name] = row
    return ("-- 由 animgen textures 生成，不要手改。自己画的特效贴图：名字 → 资产 id 和序列帧设置（id 为空 = 还没上传，运行时退回内置贴图）。\n"
            f"return {_to_luau(table)}\n")


def write_module(library_dir: Path) -> Path:
    stats = json.loads((library_dir / "vfx_textures" / "stats.json").read_text(encoding="utf-8"))
    out = library_dir / "vfx_templates" / "FxTextures.luau"
    out.write_text(textures_module(load_specs(library_dir), stats, load_registry(library_dir)), encoding="utf-8")
    return out


def draw(cfg: Config, names: list[str] | None = None, sheet: bool = False) -> dict[str, Any]:
    lib = cfg.resolve("library_dir")
    specs, d = load_specs(lib), lib / "vfx_textures"
    bad = [n for n in names or [] if n not in specs]
    if bad:
        raise SystemExit(f"textures.json 里没有 {bad}")
    cmd = [blender_python(), str(REPO_ROOT / "scripts" / "vfx_textures.py"), str(d / "textures.json"), str(d), *(names or [])]
    png = cfg.resolve("out_dir") / "vfx_textures" / "sheet.png"
    if sheet:
        png.parent.mkdir(parents=True, exist_ok=True)
        cmd += ["--sheet", str(png)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    line = next((x for x in r.stdout.splitlines() if x.startswith("RESULT ")), None)
    if r.returncode or not line:
        raise SystemExit(f"画贴图失败：\n{r.stderr[-1500:]}")
    new = json.loads(line[7:])
    sp = d / "stats.json"
    stats = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    stats = {n: v for n, v in sorted({**stats, **new}.items()) if n in specs}
    sp.write_text(json.dumps(stats, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    module = write_module(lib)
    return {"drawn": list(new), "problems": {n: s["problems"] for n, s in new.items() if s["problems"]},
            "module": str(module), "sheet": str(png) if sheet else None, "need_upload": pending(lib)}


# ---------------------------------------------------------------- 上传
def pending(library_dir: Path) -> list[str]:
    reg = load_registry(library_dir)["textures"]
    out = []
    for n in load_specs(library_dir):
        p = library_dir / "vfx_textures" / f"{n}.png"
        if p.exists() and reg.get(n, {}).get("hash") != file_hash(p):
            out.append(n)
    return out


def upload(cfg: Config, names: list[str] | None = None, confirm: bool = False) -> dict[str, Any]:
    """把没传过或改过的图传到当前登录 Studio 的账号（经 Studio MCP 的 upload_image）。对外且不可撤回：第一次要先问人。"""
    lib = cfg.resolve("library_dir")
    todo = [n for n in pending(lib) if not names or n in names]
    if not confirm or not todo:
        return {"dry_run": not confirm, "need_upload": todo}
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    from animgen.tools.studio import make_studio

    mcp = make_studio(cfg.studio).mcp  # 会检查 PlaceId 白名单

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(lib / "vfx_textures")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    reg = load_registry(lib)
    raw = []
    try:
        for i in range(0, len(todo), 6):
            batch = todo[i:i + 6]
            urls = {f"http://127.0.0.1:{srv.server_port}/{n}.png": n for n in batch}
            text = mcp.call_text("upload_image", {"imagePaths": list(urls)}, timeout=300)
            raw.append(text)
            for url, n in urls.items():
                m = re.search(re.escape(url) + r'"?\s*:\s*"?(?:rbxassetid://)?(\d+)', text)
                if m:
                    reg["textures"][n] = {"asset_id": int(m.group(1)), "hash": file_hash(lib / "vfx_textures" / f"{n}.png"),
                                          "uploaded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
            p = lib / REGISTRY
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    finally:
        srv.shutdown()
    write_module(lib)
    left = [n for n in todo if n in pending(lib)]
    return {"dry_run": False, "uploaded": [n for n in todo if n not in left], "failed": left, **({"raw": raw} if left else {})}
