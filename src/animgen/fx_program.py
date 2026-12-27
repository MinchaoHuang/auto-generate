"""特效程序：agent 在 vfx.json 的 "layers" 里按帧写形状层，这里检查写法并换算成 fx_layers 模板的参数。
运行时在 library/vfx_templates/fx_layers.luau，写法说明在 .agents/skills/animgen-vfx/SKILL.md。不调用任何大模型。"""
from __future__ import annotations

import copy
import math
from typing import Any

EASES = {"lin", "in", "in3", "out", "out3", "io"}
MATERIALS = {"Neon", "Ice", "Glass", "ForceField", "SmoothPlastic", "Slate", "Rock", "Basalt", "CrackedLava", "Sand", "Metal", "Wood"}
TEXTURES = {"sparkle", "spark", "fire", "smoke", "flash", "shockwave", "glow", "vortex", "square", "element", "element_spark"}
PARTS = {"root", "Head", "UpperTorso", "LowerTorso",
         *(f"{s}{p}" for s in ("Left", "Right") for p in ("UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot"))}
ALIASES = {"wind": "air", "rock": "earth", "stone": "earth", "thunder": "lightning", "electric": "lightning", "frost": "ice"}
COMMON = {"id", "note", "kind", "frames", "at", "follow", "pos", "rot", "scale", "alpha", "color", "color2", "seed", "min_quality"}
# 每种层：{字段: 每帧的值有几个数（0 = 单个数，None = 不随时间变）}
KEYED = {"arc": {"radius": 0, "span": 0, "width": 0, "head": 0, "tail": 0, "spin": 0}, "ribbon": {"width": 0}, "bolt": {"width": 0, "to": 3},
         "solid": {"size": 3}, "shards": {"grow": 0}, "shell": {"grow": 0}, "light": {"range": 0, "power": 0}, "particles": {}}
FIXED = {"arc": {"tilt", "taper", "core", "glow", "strands", "thin"}, "ribbon": {"life", "core", "glow"}, "bolt": {"to_at", "jag", "rate", "core", "glow"},
         "solid": {"shape", "material"},
         "shards": {"count", "area", "r", "size", "shape", "material", "parts", "vary", "lean", "stagger", "fly", "speed", "gravity", "fly_dir"},
         "shell": {"parts", "chunks", "pad", "material", "stagger", "fly", "speed", "gravity", "fly_dir"},
         "light": set(),
         "particles": {"texture", "rate", "burst", "size", "life", "speed", "dir", "spread", "accel", "drag", "stretch", "spin", "area_size",
                       "opacity", "glow", "bright", "front", "outward"}}
DEFAULTS: dict[str, dict[str, Any]] = {
    "arc": {"radius": 2.5, "span": 120, "width": 0.8, "head": 1, "tail": 0, "spin": 0}, "ribbon": {"width": 0.6}, "bolt": {"width": 0.25},
    "solid": {"size": [1, 1, 1]}, "shards": {"grow": 1}, "shell": {"grow": 1}, "light": {"range": 8, "power": 4}, "particles": {}}
NEEDS = {"bolt": ["to"], "shards": ["count", "size"], "particles": ["size", "life", "speed"]}
VEC3 = {"dir", "accel", "fly_dir", "area_size"}
MAX_PARTS, MAX_PARTICLES, MAX_SECONDS = 160, 220, 6.0
# 光带（Beam）：arc、ribbon、bolt 各由几条带子叠成，每条带子又分好几段，每段一个 Beam。和 fx_layers.luau 的 strips、BUILD 对应
BANDS = {"pc": 16, "phone": 9}
SEGMENTS = {"ribbon": 16, "bolt": 12}
QUALITY = {"pc": 1.0, "phone": 0.5}  # FxKit.quality：触屏最高 0.5
PHONE_BEAMS = 400  # 手机上同时超过这么多光带就提醒。初定值，要在真机上测过帧率再改


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _value(v: Any, n: int) -> bool:
    return _num(v) if n == 0 else isinstance(v, list) and len(v) == n and all(map(_num, v))


def _keys(v: Any, n: int, start: int, fps: float) -> list[list[Any]] | str:
    """常数或 [[帧, 值, 缓动?], …] → [[秒, 值, 缓动?], …]。出错时返回说明。"""
    if _value(v, n):
        return [[0, v]]
    want = "一个数" if n == 0 else f"{n} 个数的列表"
    if not isinstance(v, list) or not v:
        return f"要写{want}，或 [[帧, 值, 缓动], …]"
    out, last = [], -math.inf
    for k in v:
        if not (isinstance(k, list) and len(k) in (2, 3) and _num(k[0]) and _value(k[1], n)):
            return f"关键帧 {k!r} 要写成 [帧, {want}, 缓动?]"
        if len(k) == 3 and k[2] not in EASES:
            return f"不认识的缓动 {k[2]!r}（有 {'、'.join(sorted(EASES))}）"
        if k[0] <= last:
            return f"关键帧 {k[0]} 没有按顺序写"
        last = k[0]
        out.append([round((k[0] - start) / fps, 4), *k[1:]])
    return out


def _color_ok(c: Any) -> bool:
    return c in ("main", "accent", "core", "deep") or (isinstance(c, list) and len(c) == 3 and all(_num(x) and 0 <= x <= 255 for x in c))


def _layer(L: dict[str, Any], i: int, fps: float) -> tuple[dict[str, Any], list[str]]:
    name = f"layers[{i}]" + (f"（{L['id']}）" if L.get("id") else "")
    kind = L.get("kind")
    if kind not in KEYED:
        return {}, [f"{name} 的 kind 要是 {'、'.join(KEYED)}，现在是 {kind!r}"]
    fr = L.get("frames")
    if not (isinstance(fr, list) and len(fr) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in fr) and 0 <= fr[0] < fr[1]):
        return {}, [f"{name} 要写 frames: [起始帧, 结束帧]（整数）"]
    errs = []
    a, b = fr
    dur = (b - a) / fps
    if dur > MAX_SECONDS:
        errs.append(f"{name} 持续 {dur:.1f} 秒，最多 {MAX_SECONDS:.0f} 秒")
    extra = set(L) - COMMON - set(KEYED[kind]) - FIXED[kind]
    if extra:
        errs.append(f"{name} 是 {kind}，不认识的字段 {sorted(extra)}")
    miss = [k for k in NEEDS.get(kind, []) if k not in L]
    if miss:
        errs.append(f"{name} 缺 {miss}")
    out: dict[str, Any] = {"kind": kind, "dur": round(dur, 4), "seed": L.get("seed", i + 1), "color": L.get("color", "main"),
                           "at": L.get("at", "root")}
    # 贴身的层默认跟着走，挂在 root 的默认留在原地
    out["follow"] = bool(L.get("follow", out["at"] != "root" or kind in ("shell", "ribbon")))
    keyed = {"pos": 3, "rot": 3, "scale": 0, "alpha": 0, **KEYED[kind]}
    fade = min(6, (b - a) / 3)
    default = {"pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1, "alpha": [[a, 1], [b - fade, 1], [b, 0, "in"]], **DEFAULTS[kind]}
    for k, n in keyed.items():
        if k not in L and k not in default:
            continue
        got = _keys(L.get(k, default.get(k)), n, a, fps)
        if isinstance(got, str):
            errs.append(f"{name}.{k} {got}")
        else:
            out[k] = got
    for k in FIXED[kind]:
        if k in L:
            out[k] = copy.deepcopy(L[k])
    for k in ("color2", "min_quality"):
        if k in L:
            out[k] = L[k]
    for k in ("color", "color2", "core"):
        if k in out and not _color_ok(out[k]):
            errs.append(f"{name}.{k} 要写 main、accent、core、deep 或 [r, g, b]")
    for k in ("at", "to_at"):
        if k in out and out[k] not in PARTS:
            errs.append(f"{name}.{k} 没有 {out[k]!r} 这个部位（R15 部件名或 root）")
    for p in L.get("parts", []):
        if p not in PARTS - {"root"}:
            errs.append(f"{name}.parts 没有 {p!r} 这个部位")
    if "material" in L and L["material"] not in MATERIALS:
        errs.append(f"{name}.material 要是 {'、'.join(sorted(MATERIALS))}")
    if "texture" in L and L["texture"] not in TEXTURES:
        errs.append(f"{name}.texture 要是 {'、'.join(sorted(TEXTURES))}")
    for k in VEC3 & set(L):
        if not _value(L[k], 3):
            errs.append(f"{name}.{k} 要写 3 个数")
    choices = {"shape": {"solid": ("ball", "cylinder", "box"), "shards": ("spike", "chunk")}.get(kind, ()),
               "area": ("ring", "disc", "ball", "body"), "taper": ("both", "tail", "none")}
    for k, ok in choices.items():
        if k in L and L[k] not in ok:
            errs.append(f"{name}.{k} 要是 {'、'.join(ok)}")
    if "fly" in L:
        if not _num(L["fly"]) or not a <= L["fly"] < b:
            errs.append(f"{name}.fly 要是 {a} 到 {b} 之间的帧号")
        else:
            out["fly"] = round((L["fly"] - a) / fps, 4)
    pairs = {"particles": ("size", "life", "speed"), "shards": ("size",)}.get(kind, ())
    for k in pairs:
        if k in L and not _value(L[k], 2):
            errs.append(f"{name}.{k} 要写 2 个数")
    for k in FIXED[kind] - set(choices) - set(pairs) - VEC3 - {"parts", "material", "texture", "core", "to_at", "fly"}:
        if k in L and not _num(L[k]):
            errs.append(f"{name}.{k} 要写一个数")
    if kind == "arc" and "span" in out:
        out["span_max"] = max(k[1] for k in out["span"])
    if kind == "ribbon":
        out.setdefault("life", 0.25)
    if kind == "shards" and out.get("area") not in ("body", "ball", "ring", "disc"):
        out["area"] = "ring"
    if kind == "particles" and not (L.get("rate") or L.get("burst")):
        errs.append(f"{name} 要写 rate（每秒几粒）或 burst（开始时一次放几粒）")
    return out, errs


def _cost(L: dict[str, Any]) -> tuple[int, int]:
    """(部件数, 粒子数)。"""
    if L["kind"] == "shards" and _num(L.get("count")):
        return int(L["count"]) * (1 if L.get("shape") == "chunk" else 2), 0
    if L["kind"] == "shell":
        return len(L.get("parts") or range(15)) * int(L.get("chunks", 2)), 0
    if L["kind"] == "particles" and _value(L.get("life"), 2):
        return 1, int((L.get("burst") or 0) + (L.get("rate") or 0) * min(L["dur"], L["life"][1]))
    return 1, 0


def _beams(L: dict[str, Any], tier: str) -> int:
    if L["kind"] == "arc":
        n = min(24, max(8, math.ceil(L["span_max"] / 15)))
        return n * (math.ceil(L["strands"] * (0.5 + 0.5 * QUALITY[tier])) if L.get("strands") else BANDS[tier])
    return SEGMENTS.get(L["kind"], 0) * BANDS[tier]


def cost(plan: dict[str, Any]) -> dict[str, Any]:
    """整套特效最忙那一帧要画多少东西，电脑（画质 1）和手机（0.5）各算一遍。只数个数，不等于帧率。plan 是带 layers 的原计划。"""
    fps, rows = float(plan.get("fps", 30)), []
    for i, L in enumerate(plan.get("layers") or []):
        got, bad = _layer(L, i, fps)
        if not bad:
            rows.append((L, got))
    out: dict[str, Any] = {}
    for tier, q in QUALITY.items():
        live = [(L["frames"], L.get("id") or f"layers[{i}]", _beams(g, tier), *_cost(g)) for i, (L, g) in enumerate(rows) if L.get("min_quality", 0) <= q]
        best: dict[str, Any] = {"beams": 0, "parts": 0, "particles": 0}
        for f in sorted({x[0][0] for x in live}):
            on = [x for x in live if x[0][0] <= f < x[0][1]]
            n = sum(x[2] for x in on)
            if n > best["beams"]:
                best.update(beams=n, frame=f, heaviest=[f"{x[1]} {x[2]}" for x in sorted(on, key=lambda x: -x[2])[:3] if x[2]])
            best["parts"] = max(best["parts"], sum(x[3] for x in on))
            best["particles"] = max(best["particles"], sum(x[4] for x in on))
        out[tier] = best
    p = out["phone"]
    if p["beams"] > PHONE_BEAMS:
        out["warning"] = (f"手机上第 {p['frame']} 帧同时有 {p['beams']} 条光带（建议不超过 {PHONE_BEAMS}），最重的是 {'、'.join(p['heaviest'])}："
                          "合并弧光和拖尾、缩短重叠时间，或给陪衬层写 min_quality 0.6 让手机跳过")
    return out


def compile_layers(plan: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """把 plan["layers"] 换成 fx_layers 模板条目（同一帧开始的合成一条），需要的 marker 自动补上。"""
    plan = {**plan}
    if plan.get("element"):
        plan["element"] = ALIASES.get(plan["element"], plan["element"])
    if "layers" not in plan:
        return plan, []
    layers = plan.pop("layers")
    fps = float(plan.get("fps", 30))
    errs: list[str] = []
    shift = (plan.get("view") or {}).get("shift", [0, 0, 0])
    if not (isinstance(shift, list) and len(shift) == 3 and all(isinstance(x, (int, float)) for x in shift)):
        errs.append("view.shift 要写成 [左, 上, 前] 三个数")
    groups: dict[int, list[dict[str, Any]]] = {}
    live: list[tuple[int, int, int, int]] = []
    for i, L in enumerate(layers):
        if not isinstance(L, dict):
            errs.append(f"layers[{i}] 要写成对象")
            continue
        got, bad = _layer(L, i, fps)
        errs += bad
        if not bad:
            groups.setdefault(L["frames"][0], []).append(got)
            live.append((*L["frames"], *_cost(got)))
    for f in sorted({x[0] for x in live}):
        for k, (cap, what) in enumerate(((MAX_PARTS, "部件"), (MAX_PARTICLES, "粒子"))):
            n = sum(x[2 + k] for x in live if x[0] <= f < x[1])
            if n > cap:
                errs.append(f"第 {f} 帧同时有 {n} 个{what}，手机跑不动，上限 {cap}")
    markers, effects = list(plan.get("markers", [])), list(plan.get("effects", []))
    for f, ls in sorted(groups.items()):
        m = next((m for m in markers if m["frame"] == f), None)
        if m is None:
            m = {"name": f"fx_{f}", "frame": f}
            markers.append(m)
        effects.append({"marker": m["name"], "template": "fx_layers", "params": {"layers": ls}})
    plan["markers"] = sorted(markers, key=lambda m: m["frame"])
    plan["effects"] = effects
    return plan, errs


def shot_frames(plan: dict[str, Any], frames: int, n: int = 10) -> list[int]:
    """联系表截哪几帧：作者写了 shots 就用它；否则从第一层开始到最后一层结束，起点多、收尾少。"""
    if plan.get("shots"):
        return sorted({int(x) for x in plan["shots"]})
    layers = plan.get("layers") or []
    if not layers:
        return []
    a, b = min(L["frames"][0] for L in layers), max(L["frames"][1] for L in layers)
    want = [a + 1] + [L["frames"][0] + 3 for L in layers]
    want += [round(a + (b - a) * (k + 0.5) / n) for k in range(n)]
    out: list[int] = []
    for f in sorted(set(want)):  # 太挤的并掉
        if not out or f - out[-1] >= max(2, (b - a) / (n * 1.6)):
            out.append(f)
    return [f for f in out if f < max(b, frames)][: n + 2]


def sheet_rows(shots: dict[str, list[str]]) -> dict[str, list[str]]:
    """联系表放哪几组：第一种元素全放，其余元素只换颜色，放第一个体型的右前方就够，图小一半看得更清楚。"""
    first = next(iter(shots), "").split("/")[:2]
    return {k: v for k, v in shots.items() if k.split("/")[0] == first[0] or k.split("/")[1:] == first[1:]}
