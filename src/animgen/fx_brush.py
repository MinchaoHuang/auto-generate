"""自造画笔：8 种现成的层不够用时，agent 用 Luau 写一种新的层，存成 out/<clip>/brushes/<名字>.luau，layers 里 kind 写它的名字。
这里读画笔开头的说明、查代码能不能进游戏、离线跑一遍量部件数和手机负担，导出时存进 library/vfx_brushes/ 给以后的动作用。
运行时的工具箱在 library/vfx_templates/fx_layers.luau，写法说明在 .agents/skills/animgen-vfx/brush.md。不调用任何大模型。"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

NAME = re.compile(r"[a-z][a-z0-9_]{2,30}")
HEAD = re.compile(r"\s*--\[\[brush\s*(\{.*?\})\s*\]\]", re.S)
TYPES = {"color", "part"}
# 画笔里不能出现的名字 → 该怎么做。游戏里客户端不能现场编译代码，画笔会变成 ModuleScript，所以只留画图要用的东西
BANNED = {
    **dict.fromkeys(("game", "script", "plugin", "require", "loadstring", "getfenv", "setfenv", "_G", "shared"), "画笔只能用 env 给的东西，不能碰游戏的其他部分"),
    **dict.fromkeys(("task", "spawn", "delay", "wait", "coroutine", "os", "tick", "time", "elapsedTime"), "每帧都会带着时间 t 调 draw，样子只由 t 决定，不要自己计时"),
    **dict.fromkeys(("Instance", "Clone"), "新建用 env.new，照着部件复制用 env.copy（会去掉关节和碰撞）"),
    "workspace": "镜头位置用 env.eye()，地面高度用 env.groundY", "random": "随机数用 Random.new(L.seed)，每次播放才一样",
    "kit": "贴图用 env.texture.<名字>，颜色用 env.color(...)",
}
BODIES = ("Masculine",)


@dataclass
class Brush:
    name: str
    code: str
    about: str = ""
    fields: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def sha(self) -> str:
        return hashlib.sha256(self.code.encode()).hexdigest()[:16]

    @property
    def realtime(self) -> bool:
        """粒子和 Trail 由引擎按实时推进，Studio 截图时要等。"""
        return bool(re.search(r"\b(ParticleEmitter|Trail)\b", self.code))


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def parse(name: str, code: str) -> tuple[Brush, list[str]]:
    b, errs, where = Brush(name, code), [], f"画笔 {name}"
    if not NAME.fullmatch(name):
        errs.append(f"{where}：名字要用小写英文、数字、下划线，3–31 个字符")
    m = HEAD.match(code.replace("--!strict", "", 1))
    if not m:
        return b, [*errs, f"{where}：文件开头要有 --[[brush {{\"about\": \"画什么\", \"fields\": {{…}}}} ]]，写法见 brush.md"]
    try:
        head = json.loads(m[1])
    except ValueError as e:
        return b, [*errs, f"{where}：开头的 JSON 读不了（{e}）"]
    b.about, b.fields = str(head.get("about") or ""), head.get("fields") or {}
    if not b.about:
        errs.append(f"{where}：about 要写一句画的是什么，以后别的动作靠它找画笔")
    from animgen.fx_program import COMMON

    for k, f in b.fields.items():
        if k in COMMON | {"dur", "n", "brush"}:
            errs.append(f"{where}：字段 {k} 和所有层共有的字段重名")
        elif not isinstance(f, dict) or "default" not in f:
            errs.append(f"{where}：字段 {k} 要写 default")
        elif f.get("keys") and not (_num(f["default"]) or isinstance(f["default"], list) and f["default"] and all(map(_num, f["default"]))):
            errs.append(f"{where}：字段 {k} 能写关键帧（keys），default 只能是一个数或一组数，不能是关键帧。非写关键帧不可的字段加 required: true")
        elif f.get("type") not in (None, *TYPES):
            errs.append(f"{where}：字段 {k} 的 type 只有 {'、'.join(sorted(TYPES))}，其他类型看 default 就知道，不用写")
    text = re.sub(r"--\[(=*)\[.*?\]\1\]|--[^\n]*", lambda x: "\n" * x[0].count("\n"), code, flags=re.S)
    bare = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', '""', text)
    for i, (line, raw) in enumerate(zip(bare.split("\n"), text.split("\n")), 1):
        for w in dict.fromkeys(re.findall(r"[A-Za-z_]\w*", line)):
            if w in BANNED:
                errs.append(f"{where} 第 {i} 行：不能用 {w}。{BANNED[w]}")
        if re.search(r"rbxasset|https?:", raw):
            errs.append(f"{where} 第 {i} 行：不能引用素材或网址。只用 Roblox 自带的形状、材质和 env.texture 里的贴图")
    return b, errs


def load(kinds: set[str], library: Path, own: Path | None = None) -> tuple[dict[str, Brush], list[str]]:
    """读用到的画笔：先找这个动作自己的（out/<clip>/brushes），再找库里的。都没有的不报错，由 fx_program 说明有哪些 kind。"""
    got, errs = {}, []
    for k in sorted(kinds):
        for d in (own, library / "vfx_brushes"):
            if d and NAME.fullmatch(k) and (d / f"{k}.luau").exists():
                got[k], bad = parse(k, (d / f"{k}.luau").read_text(encoding="utf-8"))
                errs += bad
                break
    return got, errs


def compile_fields(b: Brush, L: dict[str, Any], start: int, fps: float) -> tuple[dict[str, Any], list[str]]:
    """一层里画笔自己的字段：没写的用默认值，能写关键帧的换算成秒。"""
    from animgen.fx_program import PARTS, _color_ok, _keys

    out, errs = {}, []
    for k, f in b.fields.items():
        if f.get("required") and k not in L:
            errs.append(f"{k} 要写，画笔 {b.name} 靠它才画得出东西")
        v, d = L.get(k, f["default"]), f["default"]
        if f.get("keys"):
            out[k] = _keys(v, 0 if _num(d) else len(d), start, fps)
            if isinstance(out[k], str):
                errs.append(f"{k} {out[k]}")
            continue
        out[k] = v
        if f.get("type") == "color":
            if not _color_ok(v):
                errs.append(f"{k} 要写 main、accent、core、deep 或 [r, g, b]")
        elif f.get("type") == "part":
            if v not in PARTS:
                errs.append(f"{k} 没有 {v!r} 这个部位（R15 部件名或 root）")
        elif "choices" in f:
            if v not in f["choices"]:
                errs.append(f"{k} 要是 {'、'.join(map(str, f['choices']))}")
        elif not (_num(v) if _num(d) else isinstance(v, type(d))):
            errs.append(f"{k} 要写和默认值 {d!r} 一样的类型")
    return out, errs


def check(cand: Any, plan: dict[str, Any], settings: dict[str, Any] | None = None) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """把用了自造画笔的层离线跑一遍（真的运行时，假的 Roblox）。返回 {第几层: {画质: [每帧 (部件, 光带, 粒子)]}} 和问题。
    查：有没有报错；同一时刻重画两次一样吗；每秒 30 次和 60 次画出来的数量一样吗；放完收干净了吗。"""
    import tempfile

    from animgen.fx_program import QUALITY
    from animgen.tools import offline_fx, offline_studio

    effects = [{**e, "params": {"layers": ls}} for e in plan["effects"] if e.get("template") == "fx_layers"
               for ls in [[x for x in e["params"]["layers"] if x.get("brush")]] if ls]
    if not effects:
        return {}, []
    frame = {m["name"]: m["frame"] for m in plan["markers"]}
    last = max(frame[e["marker"]] + round(x["dur"] * cand.fps) for e in effects for x in e["params"]["layers"]) + 2
    sizes, ground, _, poses = offline_studio._body(cand, BODIES[0], list(range(cand.frames)))
    rows = [{n: offline_fx._flat(cf) for n, cf in p.items()} for p in poses]
    luau = offline_fx.find_luau((settings or {}).get("luau"))
    only = {**plan, "effects": effects}
    res: dict[int, dict[str, Any]] = {}
    problems: list[str] = []
    runs: dict[str, list[dict[int, list[int]]]] = {}
    for tier, q, sub in (*((t, q, 1) for t, q in QUALITY.items()), ("fast", 1.0, 2)):
        with tempfile.TemporaryDirectory() as t:
            try:
                scene, info = offline_fx.simulate(only, {
                    "fps": cand.fps, "frames": cand.frames, "ground": ground, "element": plan.get("element") or "fire", "quality": q,
                    "sizes": {"HumanoidRootPart": [2, 2, 1], **sizes}, "poses": rows, "markers": plan["markers"], "shots": [last], "views": [],
                    "check": {"sub": sub, "last": last}}, luau, Path(t), timeout=90)
            except RuntimeError as e:
                return {}, [str(e)]
            runs[tier] = []
            for line in scene.read_text(encoding="utf-8").splitlines():
                at: dict[int, list[int]] = {}
                for n, *c in json.loads(line)["n"]:
                    at[int(n)] = [int(x) for x in c]
                runs[tier].append(at)
        problems += [w for w in info["warnings"] if "出错" in w]
        if info["again"]:
            problems.append(f"第 {info['again']} 帧同一时刻重画一次，画面变了。样子要只由 t 决定：游戏里一秒画几次不固定，别每次调 draw 就加一点")
        if info["left"]:
            problems.append(f"放完还剩 {len(info['left'])} 个东西没收（{'、'.join(sorted(set(info['left'])))}），都要放在 env.folder 里")
    if problems:
        return {}, list(dict.fromkeys(problems))
    layer = {x["n"]: x["kind"] for e in effects for x in e["params"]["layers"]}
    for n, kind in layer.items():
        for tier in QUALITY:
            res.setdefault(n, {})[tier] = [at.get(n, [0, 0, 0]) for at in runs[tier]]
        a, b = ([max(at.get(n, [0, 0, 0])[i] for at in runs[t]) for i in range(3)] for t in ("pc", "fast"))
        if any(abs(x - y) > max(3, 0.25 * max(x, y)) for x, y in zip(a, b)):
            problems.append(f"画笔 {kind}：每秒画 30 次时最多有部件 {a[0]}、光带 {a[1]}、粒子 {a[2]}，画 60 次变成 {b[0]}、{b[1]}、{b[2]}。数量不能跟着帧率变，按 t 算")
        if not any(any(x) for x in res[n]["pc"]):
            problems.append(f"画笔 {kind} 从头到尾没画出东西")
    return res, list(dict.fromkeys(problems))


def users(library: Path, name: str, but: str) -> list[str]:
    """别的动作里哪些用了这支画笔。"""
    out = []
    for p in sorted((library / "vfx_plans").glob("*.json")):
        plan = json.loads(p.read_text(encoding="utf-8"))
        if p.stem != but and any(isinstance(L, dict) and L.get("kind") == name for L in plan.get("layers") or []):
            out.append(p.stem)
    return out


def clash(library: Path, clip: str, codes: dict[str, str]) -> list[str]:
    """改了别的动作也在用的画笔：要另起名字，不然那些动作会跟着变。"""
    errs = []
    for name, code in codes.items():
        p = library / "vfx_brushes" / f"{name}.luau"
        if p.exists() and p.read_text(encoding="utf-8") != code and (who := users(library, name, clip)):
            errs.append(f"画笔 {name} 改过了，但 {'、'.join(who)} 也在用库里那份。给这份换个名字")
    return errs


def write(folder: Path, codes: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, code in codes.items():
        (folder / f"{name}.luau").write_text(code, encoding="utf-8")


def shas(folder: Path, names: Any) -> dict[str, str]:
    """现在这几支画笔的指纹；文件不在的不列。"""
    return {n: Brush(n, (folder / f"{n}.luau").read_text(encoding="utf-8")).sha for n in sorted(names) if (folder / f"{n}.luau").exists()}
