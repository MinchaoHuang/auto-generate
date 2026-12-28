"""把选定的动作发布成 Roblox Animation 资产，并生成给游戏用的运行时包（game kit）。

路径（2026-12-21 调研，见 proposal.md「自动上传进游戏」）：
  在开着的 Studio 里用 StudioMCP 的 execute_luau 搭带 KeyframeMarker 的 KeyframeSequence，再调
  AssetService:CreatePlatformContentAsync(kfs, Enum.AssetType.Animation, opts) 发布。
  - 认证用 Studio 登录的账号，不需要 API key；MCP 调用受 Assistant 权限里的 Open Cloud `asset:write` 控制。
  - 再次发布同一个 clip 时用 UpdateTarget 发新版本，资产 ID 不变，游戏里的引用不用改。
  - 资产归属：CreatorId / CreatorType（用户或群组）。资产要和游戏同一个所有者才能直接播放，
    否则要给游戏授权 Use（`animgen grant`，走 Open Cloud Asset Permissions API，需要 API key）。

上传是对外操作：`animgen publish` 默认只列计划（dry run），加 `--upload` 才真的发布。
发布记录写在 library/published/animations.json（进 git，资产 ID 不是秘密）。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import urllib.request
from pathlib import Path
from typing import Any

from animgen.config import REPO_ROOT, Config
from animgen.tools import delivery

LUAU_DIR = REPO_ROOT / "studio" / "src"
REGISTRY = "published/animations.json"


def parse_creator(s: str | None) -> dict[str, Any] | None:
    """'user:123' / 'group:456' → {"type": "User"/"Group", "id": 123}。"""
    if not s:
        return None
    kind, _, num = s.partition(":")
    kind = kind.strip().lower()
    if kind not in ("user", "group") or not num.strip().isdigit():
        raise SystemExit(f"creator 写成 user:<用户ID> 或 group:<群组ID>，现在是 {s!r}")
    return {"type": kind.capitalize(), "id": int(num)}


def _creator_str(c: dict[str, Any] | None) -> str | None:
    return f"{c['type'].lower()}:{c['id']}" if c else None


def load_registry(cfg: Config) -> dict[str, Any]:
    p = cfg.resolve("library_dir") / REGISTRY
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"animations": {}}


def save_registry(cfg: Config, reg: dict[str, Any]) -> Path:
    p = cfg.resolve("library_dir") / REGISTRY
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def content_hash(kf: dict[str, Any]) -> str:
    """动作数据和 marker 的指纹：没变就不重复发布。"""
    key = {k: kf.get(k) for k in ("fps", "frames", "rotations", "root", "markers")}
    blob = json.dumps(key, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def load_bundle(cfg: Config, clip: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """读 `animgen vfx` 的导出：关节数据（含 marker）和特效计划 bundle。"""
    from animgen.vfx_recipes import expand as expand_recipes

    out = cfg.resolve("out_dir") / clip
    exp = out / "export"
    kf_path = exp / f"{clip}.keyframes.json"
    if not kf_path.exists():
        raise SystemExit(f"{clip}：没有 {kf_path}，先跑 animgen vfx {clip} 导出")
    kf = json.loads(kf_path.read_text(encoding="utf-8"))
    bpath = exp / f"{clip}.bundle.json"
    if bpath.exists():
        bundle = json.loads(bpath.read_text(encoding="utf-8"))
    else:  # 老的导出没有 bundle.json：按 vfx.json 重建（和 animgen vfx 导出时的规则一样）
        plan = json.loads((out / "vfx.json").read_text(encoding="utf-8")) if (out / "vfx.json").exists() else {}
        plan, errs = expand_recipes(plan, cfg.resolve("library_dir") / "vfx_recipes", out / "brushes")
        if errs:
            raise SystemExit(f"{clip}：vfx.json 有问题：" + "；".join(errs))
        bundle = {"clip": clip, "candidate": kf["id"], "fps": kf["fps"], "frames": kf["frames"],
                  "fade": kf.get("meta", {}).get("fade", {}), "markers": kf.get("markers", []),
                  "effects": plan.get("effects", []), "procedural": plan.get("procedural", []),
                  **({"element": plan["element"]} if plan.get("element") else {})}
    # 循环和位移信息从动作数据里补：2026-12-27 之前的导出没有 travel，更早的连 loop 也没有
    for key, val in (("loop", delivery.loop_info(kf.get("meta") or {})), ("travel", delivery.travel_path(kf))):
        if val:
            bundle[key] = val
    return kf, bundle


def _parse_content(uri: str) -> tuple[str, int]:
    body = uri.split("rbxassetid://", 1)[-1]
    aid, _, rest = body.partition("&")
    ver = 1
    for part in rest.split("&"):
        if part.startswith("version="):
            ver = int(part.split("=", 1)[1])
    return aid, ver


def publish(cfg: Config, clips: list[str], upload: bool = False, creator: str | None = None,
            verbose: bool = True) -> dict[str, Any]:
    """列出（或执行）发布计划。新 clip 发新资产；已发布且内容变了的发新版本；没变的跳过。"""
    from animgen.datatypes import Candidate
    from animgen.tools.studio import make_studio

    def say(*a):
        if verbose:
            print("[animgen]", *a, flush=True)

    who = parse_creator(creator or cfg.publish.get("creator"))
    prefix = cfg.publish.get("name_prefix", "IE_")
    reg = load_registry(cfg)
    plan = []
    for clip in clips:
        kf, bundle = load_bundle(cfg, clip)
        h = content_hash(kf)
        old = reg["animations"].get(clip)
        if old and old.get("hash") == h:
            action = "skip"
        elif old:
            action = "update"
            if who and old.get("creator") != _creator_str(who):
                raise SystemExit(f"{clip} 已经发布在 {old.get('creator')} 名下（{old['asset_id']}），"
                                 f"新版本不能换所有者；要换就先从 {REGISTRY} 里删掉这条再发新资产")
        else:
            action = "new"
        plan.append({"clip": clip, "action": action, "candidate": kf["id"], "frames": kf["frames"],
                     "fps": kf["fps"], "markers": [m["name"] for m in kf.get("markers", [])],
                     "asset_id": old.get("asset_id") if old else None, "hash": h,
                     "name": f"{prefix}{clip}", "_kf": kf, "_bundle": bundle})
    pub = lambda: [{k: v for k, v in p.items() if not k.startswith("_")} for p in plan]  # noqa: E731
    if not upload:
        return {"dry_run": True, "creator": _creator_str(who), "plan": pub(),
                "hint": "确认账号/群组和动作后加 --upload 发布"}
    if any(p["action"] == "new" for p in plan) and not who:
        raise SystemExit("发新资产要指定所有者：--creator user:<ID> 或 group:<ID>（或在配置 [publish] creator 里写）")

    studio = make_studio(cfg.studio)
    for p in plan:
        if p["action"] == "skip":
            say(p["clip"], "没变，跳过", p["asset_id"])
            # 动画不用重传，但特效、循环、位移这些表里的内容可能变了，game kit 要用新的
            if reg["animations"][p["clip"]].get("bundle") != p["_bundle"]:
                reg["animations"][p["clip"]]["bundle"] = p["_bundle"]
                save_registry(cfg, reg)
            continue
        kf = p["_kf"]
        cand = Candidate(**{k: v for k, v in kf.items() if k != "markers"})
        desc = f"Infinity Elements · {p['clip']} · animgen {kf['id']}"
        target = f"rbxassetid://{p['asset_id']}" if p["action"] == "update" else None
        uri = studio.publish_animation(cand, kf.get("markers", []), p["name"], desc, who, target)
        aid, ver = _parse_content(uri)
        old = reg["animations"].get(p["clip"], {})
        reg["animations"][p["clip"]] = {
            "asset_id": aid, "version": ver, "creator": old.get("creator") or _creator_str(who),
            "name": p["name"], "candidate": kf["id"], "hash": p["hash"],
            "published_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "bundle": p["_bundle"],
            "granted_universes": old.get("granted_universes", []),
        }
        save_registry(cfg, reg)  # 每发一个就写一次，中途失败也不丢记录
        p["asset_id"], p["version"] = aid, ver
        say(p["clip"], "→", f"rbxassetid://{aid}", f"v{ver}")
    kit = build_game_kit(cfg)
    return {"dry_run": False, "creator": _creator_str(who), "plan": pub(), "game_kit": str(kit)}


# ---------------------------------------------------------------------------
def animations_module(reg: dict[str, Any], clips: list[str] | None = None) -> str:
    from animgen.steps import _to_luau

    table = {}
    for clip, rec in sorted(reg["animations"].items()):
        if clips and clip not in clips:
            continue
        b = rec.get("bundle", {})
        table[clip] = {"animationId": f"rbxassetid://{rec['asset_id']}", "version": rec.get("version"),
                       "fps": b.get("fps", 30), "frames": b.get("frames"), "loop": b.get("loop", False),
                       "fade": b.get("fade", {}), "markers": b.get("markers", []),
                       "effects": b.get("effects", []), "procedural": b.get("procedural", []),
                       **({"travel": b["travel"]} if b.get("travel") else {}),
                       **({"element": b["element"]} if b.get("element") else {})}
    return ("-- 由 animgen game-kit 从 library/published/animations.json 生成，不要手改。\n"
            "-- clip 名 → 资产 ID 和特效计划，给 AnimgenPlayer 用。\n"
            f"return {_to_luau(table)}\n")


def _brushes(reg: dict[str, Any], clips: list[str] | None) -> list[str]:
    """要放进游戏的动作用到的自造画笔。"""
    return sorted({x["kind"] for c, rec in reg["animations"].items() if not clips or c in clips
                   for e in rec.get("bundle", {}).get("effects", []) if e.get("template") == "fx_layers"
                   for x in e["params"]["layers"] if x.get("brush")})


def build_game_kit(cfg: Config, out_dir: Path | None = None, clips: list[str] | None = None) -> Path:
    """生成 out/game_kit/Animgen/：游戏里放到 ReplicatedStorage 下（Rojo 或手动拖进去）。"""
    reg = load_registry(cfg)
    root = (out_dir or cfg.resolve("out_dir") / "game_kit") / "Animgen"
    if root.exists():
        shutil.rmtree(root)
    (root / "Templates").mkdir(parents=True)
    for name in ("AnimgenPlayer", "VfxRuntime", "ProceduralLayers"):
        shutil.copy(LUAU_DIR / f"{name}.luau", root / f"{name}.luau")
    tdir = cfg.resolve("library_dir") / "vfx_templates"
    for name in ("Elements", "FxKit"):
        shutil.copy(tdir / f"{name}.luau", root / f"{name}.luau")
    for p in sorted(tdir.glob("*.luau")):
        if p.stem[:1].islower():
            shutil.copy(p, root / "Templates" / p.name)
    for name in _brushes(reg, clips):
        p = cfg.resolve("library_dir") / "vfx_brushes" / f"{name}.luau"
        if not p.exists():
            raise SystemExit(f"游戏包缺自造画笔 {p}：在做这个特效的机器上重新 animgen vfx 导出，把它提交进 git")
        shutil.copy(p, root / "Templates" / f"brush_{name}.luau")
    (root / "AnimgenAnimations.luau").write_text(animations_module(reg, clips), encoding="utf-8")
    return root


# ---------------------------------------------------------------------------
GRANT_URL = "https://apis.roblox.com/asset-permissions-api/v1/assets/permissions"


def grant(cfg: Config, clips: list[str], universe: int, upload: bool = False,
          key_env: str = "ROBLOX_OPEN_CLOUD_KEY") -> dict[str, Any]:
    """给某个游戏（universe）授权使用这些动画（Asset Permissions API，scope asset-permissions:write）。
    只有资产所有者和游戏所有者不同时才需要。API key 由人设在环境变量里，不经过聊天。"""
    reg = load_registry(cfg)
    ids = []
    for c in clips:
        rec = reg["animations"].get(c)
        if not rec:
            raise SystemExit(f"{c} 还没发布")
        ids.append(int(rec["asset_id"]))
    body = {"subjectType": "Universe", "subjectId": str(universe), "action": "Use",
            "requests": [{"assetId": i} for i in ids]}
    if not upload:
        return {"dry_run": True, "request": body, "hint": f"确认后加 --upload；需要环境变量 {key_env}"}
    key = os.environ.get(key_env)
    if not key:
        raise SystemExit(f"没有环境变量 {key_env}：在 Creator Dashboard 建 API key（权限 asset-permissions:write），"
                         f"自己 export 到环境变量，不要发到聊天里")
    req = urllib.request.Request(GRANT_URL, data=json.dumps(body).encode(), method="PATCH",
                                 headers={"x-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.loads(r.read().decode() or "{}")
    for c, i in zip(clips, ids):
        if i in res.get("successAssetIds", []):
            g = reg["animations"][c].setdefault("granted_universes", [])
            if universe not in g:
                g.append(universe)
    save_registry(cfg, reg)
    return {"dry_run": False, "response": res}
