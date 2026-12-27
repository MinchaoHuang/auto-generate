"""局部改稿：用户对一个已有的动作说一句要改什么，只动该动的部位和帧，再自动核对别处有没有被改坏。

  animgen revise open <spec.json|程序.json|候选.json> "<原句>" [--variant N] [--hit 帧] [--hit-part 部位] [--out 目录]
                                   开一份改稿：old.json 原版、new.json 要改的副本、scope.json 改动范围、task.md 说明
  animgen revise retime <目录>      scope.json 里写了 time 之后，把 new.json 的帧号整体换过去（只在还没动手改 new.json 时能用）
  animgen revise check <目录>       合并、编译、逐帧核对、出前后对照图；过了就写 result.json（可直接当动作程序用）

范围写法和核对方法见 tools/revise.py。这里只做确定性的事，不调用任何大模型。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from animgen.config import Config
from animgen.datatypes import MotionSpec
from animgen.steps import _dump, load_spec_poses
from animgen.tools import revise as rv


def _load(p: Path) -> Any:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _write_program(p: Path, prog: dict[str, Any]) -> None:
    """每条轨道一行、每个关键帧紧挨着写，改起来和看起来都比一个数一行方便。"""
    one = lambda x: json.dumps(x, ensure_ascii=False)  # noqa: E731
    rows = [f" {one(k)}: {one(v)}" for k, v in prog.items() if k != "tracks"]
    rows.append(' "tracks": {\n' + ",\n".join(f"  {one(k)}: {one(v)}" for k, v in prog["tracks"].items()) + "\n }")
    p.write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")


def source(path: Path, variant: int | None = None) -> dict[str, Any]:
    """spec、单个程序、候选文件或 library/selected/ 里的交接文件 → 动作程序。"""
    from animgen.tools.generators import ProgramGenerator

    raw = _load(path)
    if "tracks" in raw:
        return raw
    cand = raw.get("candidate") if isinstance(raw.get("candidate"), dict) else raw
    if "rotations" in cand:
        prog = (cand.get("meta") or {}).get("program_src")
        if not prog:
            raise ValueError(f"{path} 不是动作程序做的（来源 {cand.get('source')}），没有轨道可改。只挪一只手或锁一只脚用 animgen edit")
        return prog
    progs = ProgramGenerator.programs(MotionSpec.from_dict(raw))
    if variant is None and len(progs) > 1:
        raise ValueError(f"{path} 有 {len(progs)} 个版本（{'、'.join(p.get('name', '') for p in progs)}），用 --variant 0 指定改哪个")
    return progs[variant or 0]


def open_task(cfg: Config, path: Path, request: str, variant: int | None = None, hit: int | None = None, hit_part: str | None = None,
              out: Path | None = None) -> dict[str, Any]:
    from animgen.tools import program

    if not request.strip():
        raise ValueError("要给用户的原句")
    old = dict(source(path, variant))
    if hit is not None:
        old["hit"] = hit
    if hit_part is not None:
        old["hit_part"] = hit_part
    bad = program.validate(old)
    if bad:
        raise ValueError("原版程序有问题：" + "；".join(bad))
    if out is None:
        root, stem = cfg.resolve("out_dir") / "revise", Path(path).stem
        out = next(d for i in range(1, 1000) if not (d := root / f"{stem}_v{i}").exists())
    out = Path(out)
    if (out / "old.json").exists():
        raise ValueError(f"{out} 已经有一份改稿，换个目录")
    out.mkdir(parents=True, exist_ok=True)
    _write_program(out / "old.json", old)
    old = {k: v for k, v in old.items() if k != "base"}  # 在上一次改稿上接着改时，old.json 里留着上一次的 base，副本不带
    _write_program(out / "new.json", old)
    _dump(out / "scope.json", {"request": request, "change": [], "lock": [], "expect": {}})
    n = old["frames"]
    (out / "task.md").write_text("\n".join([
        f"# 局部改稿：{old.get('name') or Path(path).stem}", "", f"用户的原句：{request}", "",
        f"原版 {n} 帧，{old.get('fps', 30)} 帧/秒" + (f"，命中在第 {old['hit']} 帧" if old.get("hit") is not None else "，没写命中帧") + "。",
        "按 `.agents/skills/animgen-revise/SKILL.md` 做：先填 `scope.json`（哪些部位、哪几帧可以动，用户说了什么不许动），再改 `new.json`，",
        f"然后跑 `animgen revise check {out}`，看对照图，直到通过。`old.json` 不要改。", ""]), encoding="utf-8")
    return {"dir": str(out), "task": str(out / "task.md"), "scope": str(out / "scope.json"), "program": str(out / "new.json")}


def retime(folder: Path) -> dict[str, Any]:
    folder = Path(folder)
    old, new, scope = (_load(folder / f) for f in ("old.json", "new.json", "scope.json"))
    plain = {k: v for k, v in old.items() if k != "base"}
    done = _load(folder / "retimed.json") if (folder / "retimed.json").exists() else plain
    if new not in (plain, done):
        raise ValueError("new.json 已经改过，重排会盖掉你的改动。先把 new.json 换回 old.json 的内容，或者自己挪帧号")
    if not scope.get("time"):
        raise ValueError("scope.json 里还没写 time")
    moved = rv.retime(plain, scope["time"])
    bad = rv.check_scope(scope, old, moved["frames"])
    if bad:
        raise ValueError("；".join(bad))
    _write_program(folder / "new.json", moved)
    _write_program(folder / "retimed.json", moved)
    return {"program": str(folder / "new.json"), "frames": moved["frames"], "hit": moved.get("hit")}


def _pictures(old: Any, new: Any, scope: dict[str, Any], out: Path, frames: list[int] | None, cells: int, left: bool) -> tuple[Path, list[int]]:
    from animgen.tools import box_sheet

    back = rv.to_old(scope.get("time"))
    if not frames:  # 默认只画改动的那一段，前后各多看两帧
        ins = rv.inside(scope["change"], new.frames)
        on = [f for f in range(new.frames) if any(ins[p][f] for p in rv.PARTS) or abs(back(f) - f) > 1e-6 and f and abs(back(f) - back(f - 1) - 1) > 1e-6]
        frames = [max(0, on[0] - 2), min(new.frames - 1, on[-1] + 2)] if on else [0, new.frames - 1]
    a, b = max(0, frames[0]), min(new.frames - 1, frames[1])
    ks = [a + k for k in box_sheet.sample_frames(b - a + 1, min(cells, b - a + 1))]
    hit = new.meta.get("strike_at")
    if hit is not None and a <= hit <= b and hit not in ks:  # 命中帧一定画出来
        ks[min(range(len(ks)), key=lambda i: abs(ks[i] - hit))] = hit
    was = [round(max(0, min(old.frames - 1, back(k)))) for k in ks]
    return box_sheet.render_pair(old, new, was, ks, out, turns=[-28.0, -90.0 if left else 90.0]), ks


def check(cfg: Config, folder: Path, frames: list[int] | None = None, cells: int = 10, render: bool = True, left: bool = False) -> dict[str, Any]:
    """ok 为真要同时满足：写法没问题、没点名的都没变、用户要的变化量得到、没有新的硬指标错误。"""
    from animgen.tools import program, stages
    from animgen.tools.hard_check import hard_check
    from animgen.tools.motion_ops import conform

    folder = Path(folder)
    old, new, scope = (_load(folder / f) for f in ("old.json", "new.json", "scope.json"))
    for f in ("result.json", "candidate.json"):  # 没过就不能留着上一次的
        (folder / f).unlink(missing_ok=True)
    edited = max((folder / f).stat().st_mtime for f in ("new.json", "scope.json"))
    for f in folder.glob("compare*.png"):
        if f.stat().st_mtime < edited:
            f.unlink()
    bad = program.validate({k: v for k, v in new.items() if k != "base"})
    bad = bad or rv.check_scope(scope, old, new["frames"])
    if not bad and not scope["change"] and not scope.get("time"):
        bad = ["scope.json 的 change 还是空的：先写哪些部位、哪几帧可以动"]
    if bad:
        return {"ok": False, "problems": bad}
    merged, back = rv.merge(old, new, scope)
    spec = MotionSpec(clip=folder.name, category="", text="", frames=merged["frames"], loop=bool(old.get("loop")))
    poses = load_spec_poses(cfg, spec)
    trace: list = []
    try:
        a = conform(program.build(old, "old"), spec, poses)
        b = conform(program.build(merged, "new", trace), spec, poses)
    except ValueError as e:
        return {"ok": False, "problems": [str(e)]}
    rep = rv.compare(a, b, scope, trace)
    ca, cb = (hard_check(c, spec, cfg.hard_check, cfg.resolve("library_dir")) for c in (a, b))
    back_f = rv.to_old(scope.get("time"))

    def known(i: Any) -> bool:
        """原版同一处就有同一种提醒。"""
        same = [h for h in ca.issues if h.check == i.check and h.detail.split(" ")[0] == i.detail.split(" ")[0]]
        if not i.frames:
            return bool(same)
        a, b = back_f(i.frames[0]), back_f(i.frames[-1])
        return any(h.frames and h.frames[0] - 2 <= a and b <= h.frames[-1] + 2 for h in same)

    errors = [f"{i.frames} {i.detail}" for i in cb.issues if i.severity == "error"]
    fresh = [f"{i.frames} {i.detail}" for i in cb.issues if i.severity != "error" and not known(i)]
    fails = [e["text"] for e in rep["expect"] if not e["ok"]]
    res: dict[str, Any] = {
        "ok": not (rep["broken"] or errors or fails), "problems": [], "broken": [x["text"] for x in rep["broken"]], "errors": errors,
        "expect_missed": fails, "reverted": back, "same_frames": rep["same"], "also_changed": rep["also"], "new_warnings": fresh,
        "changed": {rv.NAMES[p]: f"最多 {v['most']} {v['unit']}（第 {v['at']} 帧）" for p, v in rep["changed"].items()},
        "measured": {k: [rep["before"][k], v] for k, v in rep["after"].items() if k in rep["before"] and v != rep["before"][k]},
        "compile": stages.report(merged, b, trace)}
    if merged.get("hit") is not None and not scope.get("time"):
        res["vfx"] = "帧号没动，原来的特效计划可以接着用" if merged["hit"] == old.get("hit") else "命中帧变了，特效计划要跟着换"
    elif scope.get("time"):
        res["vfx"] = f"时间动过，特效计划里的帧号要按 time 换算：{scope['time']}"
    if render:
        name = "compare" + (f"_{frames[0]}-{frames[1]}" if frames else "") + ("_left" if left else "")
        png, ks = _pictures(a, b, scope, folder / f"{name}.png", frames, cells, left)
        res.update(sheet=str(png), cells=ks)
    if res["ok"]:
        _dump(folder / "result.json", merged)
        _dump(folder / "candidate.json", b.to_dict())
        res["result"] = str(folder / "result.json")
    _dump(folder / "report.json", {**res, "scope": scope, "before": rep["before"], "after": rep["after"]})
    return res
