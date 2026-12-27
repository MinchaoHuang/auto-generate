"""agent 调用的工具步骤。每一步都是确定性的：不调用任何大模型。

需要判断的地方（写 spec、看图排序、决定下一步）由运行本仓库的 agent 会话完成，
做法写在 .agents/skills/ 里。一轮的顺序：

  animgen context "<需求>"              给写 spec 用的参考：相似 spec、rubric、姿势、动作库
  animgen preview <spec.json>          出候选 → 硬指标 → Studio 截帧 → 联系表，写 out/<clip>/critic_task.md
  （agent 或 critic 子代理看联系表，写 out/<clip>/reviews.json）
  animgen rank <clip>                  读 reviews.json，写 ranking.json 和给人看的 review.md
  animgen pick <clip> <candidate_id>   记录人挑的结果（不统计一致率）
  animgen viewer <clip>                把候选装进测试 place，人在 playtest 里按键切换着看（播放 + 特效）
"""

from __future__ import annotations

import contextlib
import dataclasses
import copy
import json
import math
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from animgen import dynamic_review, fx_program
from animgen.config import REPO_ROOT, Config
from animgen.datatypes import Capture, MotionSpec
from animgen.tools.timeline import retimed
from animgen.tools import delivery, evidence, pose_check
from animgen.tools.generators import default_generator, make_generators, route
from animgen.tools.hard_check import hard_check
from animgen.vfx_recipes import expand as expand_recipes
from animgen.vfx_recipes import list_recipes
from animgen.tools.library import Library
from animgen.tools.studio import make_studio, studio_lock

REVIEW_FORMAT = ('{"reviews": [{"candidate_id": "...", "score": 0.0-1.0, '
                 '"tags": [{"tag": "<library/rubric/error_tags.json 里的标签>", "frames": [起, 止], "note": "一句话"}], '
                 '"notes": ["带时间点的具体问题", "..."]}]}')


def _dump(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def contact_sheet(rows: list[list[str]], out: Path, cell_w: int = 240, crop: list[float] | None = None) -> Path | None:
    """用 Blender 自带的 numpy 把截帧拼成一张图（行 = 体型，列 = 时间）。没有 Blender 时返回 None，拼图失败时报错。
    crop：每帧先裁到这个范围（见 studio.sheet_crop），不裁时角色只有约 50 像素高，评审看不清。"""
    from animgen.tools.mixamo import blender_cmd

    try:
        cmd = blender_cmd("contact_sheet.py", [str(out), str(cell_w), *([f"--crop={','.join(map(str, crop))}"] if crop else []),
                                               *[",".join(r) for r in rows]])
    except RuntimeError:
        return None
    out.unlink(missing_ok=True)
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode or not out.exists():  # 留着上一次的旧图或者没有图，评审都会看错
        raise RuntimeError(f"联系表拼图失败 {out}：{(p.stderr or p.stdout)[-800:]}")
    return out


# ---------------------------------------------------------------------------
def context(cfg: Config, request: str) -> dict[str, Any]:
    lib = Library(cfg.resolve("library_dir"))
    out: dict[str, Any] = {
        "similar_specs": lib.similar_specs(request),
        "rubric_categories": sorted(p.stem for p in (lib.root / "rubric").glob("*.md")),
        "poses": sorted(p.stem for p in (lib.root / "poses").glob("*.json")),
        "vfx_templates": lib.vfx_templates(),
        "vfx_recipes": {k: v.get("beat", "") for k, v in list_recipes(lib.root / "vfx_recipes").items()},
        "generators": cfg.generators.get("enabled", []),
        "default_generator": default_generator(cfg.generators),
    }
    if "mixamo" in out["generators"]:
        from animgen.tools.generators import MixamoGenerator

        out["mixamo_library"] = [f.name for f in MixamoGenerator(cfg.generators.get("mixamo", {})).lib.files()]
    return out


def load_spec_poses(cfg: Config, spec: MotionSpec) -> dict[str, Any]:
    from animgen.tools.hard_check import load_pose

    poses: dict[str, Any] = {}
    for k, name in (("start", spec.start_pose), ("end", spec.end_pose)):
        if name:
            poses[k], poses[k + "_root"] = load_pose(cfg.resolve("library_dir"), name, with_root=True)
    return poses


def program_check(cfg: Config, path: Path, only: list[int] | None = None, frames: list[int] | None = None, cells: int = 16,
                  render: bool = True) -> list[dict[str, Any]]:
    """作者自查动作程序：写法、硬指标、实测数据，加方块人图和真人体型图。path 是 spec，或返工时的单个程序文件。不需要 Studio。
    frames = [起, 止] 时只画这一段的每一帧（最多 cells 格）。"""
    from animgen.tools import blocking, bodies, box_sheet, force_card, program, stages
    from animgen.tools.beats import curves
    from animgen.tools.generators import ProgramGenerator

    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if "tracks" in raw:
        spec = MotionSpec(clip=Path(path).stem, category="", text="", frames=int(raw.get("frames", 0)), loop=bool(raw.get("loop")))
        progs = [raw]
    else:
        spec = MotionSpec.from_dict(raw)
        progs = ProgramGenerator.programs(spec)
    out = cfg.resolve("out_dir") / "program_check" / spec.clip
    from animgen.tools.motion_ops import conform

    poses = load_spec_poses(cfg, spec)
    res, draw = [], []
    for i, prog in enumerate(progs):
        if only is not None and i not in only:
            continue
        row: dict[str, Any] = {"variant": i, "name": prog.get("name", ""), "problems": program.validate(prog)}
        res.append(row)
        if row["problems"]:
            continue
        trace: list = []
        c = conform(program.build(prog, f"v{i}", trace), spec, poses)
        chk = hard_check(c, spec, cfg.hard_check, cfg.resolve("library_dir"))
        m = c.meta["program"]
        speed = {h: max(range(len(v)), key=v.__getitem__) for h, v in curves(c)["hand_speed"].items()}
        row.update(ok=chk.ok, errors=[f"{x.frames} {x.detail}" for x in chk.issues if x.severity == "error"],
                   warnings=[f"{x.frames} {x.detail}" for x in chk.issues if x.severity != "error"],
                   measured={"单帧最大转角_度": chk.metrics.get("max_joint_step_deg"), "骨盆自动放低_stud": [m["dropped"], f"第 {m['dropped_at']} 帧"],
                             "身体自动抬高_stud": m["lifted"], "手够不到目标_stud和帧": m["arm_short"], "腿够不到_stud": m["leg_short"],
                             **({"腾空段_按重力挪了多少_stud": m["air"]} if "air" in m else {}),
                             "手速最快在第几帧": speed})
        row["compile"] = stages.report(prog, c, trace)
        if prog.get("poses"):
            row["pose_drift"] = blocking.drift_lines(blocking.drift(prog, c)) or ["都经过了"]
        if prog.get("hit") is not None:
            card = force_card.card(c)
            row["strike"] = force_card.line(card)[2:] if card else "命中帧前后没找到出手"
            if not prog.get("hit_part"):
                row["warnings"].append("写了 hit 没写 hit_part：力度卡和出手逐帧图会按手去找，踢腿、扫腿、肩撞会量错部位")
        if "pivot" in m:
            row["measured"]["拧脚后脚留在离写的位置多远_stud"] = m["pivot"]
        ks = box_sheet.sample_frames(c.frames, cells)
        if frames:
            a, b = max(0, frames[0]), min(c.frames - 1, frames[1])
            ks = [a + k for k in box_sheet.sample_frames(b - a + 1, min(cells, b - a + 1))]
        row["cells"] = ks
        d = dataclasses.replace(c, id=f"v{i}" + (f"_f{ks[0]}-{ks[-1]}" if frames else ""), frames=len(ks), root=[c.root[k] for k in ks],
                                rotations={j: [t[k] for k in ks] for j, t in c.rotations.items()})
        fits = {b: bodies.fit(c, b, ks) for b in bodies.NAMES}
        place = {f"{b} {s}": [bodies.hand_place(p, b, s) for p in ps] for b, ps in fits.items() for s in bodies.SIDES}
        # 整段都离身体远的手不用看
        row["measured"]["手和躯干_每格_离表面/比腰高/在中心前方_stud"] = {
            k: "  ".join("/".join(map(str, x)) for x in v) for k, v in place.items() if min(x[0] for x in v) < 0.4}
        draw.append((row, d, dataclasses.replace(c, id=d.id), ks))
    if render and draw:
        files = box_sheet.render([d for _, d, _, _ in draw], out, cells)
        real = box_sheet.render_bodies([c for *_, c, _ in draw], [k for *_, k in draw], ["Masculine"], out)
        for (row, d, _, _), png in zip(draw, real):
            row["sheet"], row["sheet_real_body"] = str(files[d.id]), str(png)
    return res


def _pose_shown(cfg: Config, clip: str) -> Path:
    return cfg.resolve("out_dir") / "blocking" / clip / "shown.json"


def poses_check(cfg: Config, path: Path, only: list[int] | None = None, render: bool = True) -> list[dict[str, Any]]:
    """先定关键姿势（试验功能，见 tools/blocking.py）：每个姿势单独编译、量几何、出大图。通过的姿势记下来，poses connect 只认这些。"""
    from animgen.tools import blocking, bodies, box_sheet
    from animgen.tools.generators import ProgramGenerator

    spec = MotionSpec.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
    out = cfg.resolve("out_dir") / "blocking" / spec.clip
    res, draw = [], []
    for i, prog in enumerate(ProgramGenerator.programs(spec)):
        if only is not None and i not in only:
            continue
        row: dict[str, Any] = {"variant": i, "name": prog.get("name", ""), "problems": blocking.validate(prog)}
        res.append(row)
        if row["problems"]:
            continue
        rep, hold = blocking.check(prog)
        ks = blocking.hold_frames(prog)
        for p, parts in zip(rep["poses"], zip(*(bodies.fit(hold, b, ks) for b in bodies.NAMES))):
            place = {f"{b} {s}": bodies.hand_place(q, b, s) for b, q in zip(bodies.NAMES, parts) for s in bodies.SIDES}
            near = {k: "/".join(map(str, v)) for k, v in place.items() if v[0] < 0.4}
            if near:
                p["手和躯干_离表面/比腰高/在中心前方_stud"] = near
        row.update(rep)
        hold.id = f"poses_v{i}"
        draw.append((row, prog, hold, ks))
    if draw and render:
        boxes = [dataclasses.replace(h, frames=len(ks), root=[h.root[k] for k in ks], rotations={j: [t[k] for k in ks] for j, t in h.rotations.items()})
                 for _, _, h, ks in draw]
        files = box_sheet.render(boxes, out, blocking.MAX_POSES, cell_px=blocking.CELL)
        real = box_sheet.render_bodies([h for _, _, h, _ in draw], [ks for *_, ks in draw], ["Masculine"], out, cell_px=blocking.CELL)
        shown = set(json.loads(_pose_shown(cfg, spec.clip).read_text(encoding="utf-8"))) if _pose_shown(cfg, spec.clip).exists() else set()
        for (row, prog, hold, _), png in zip(draw, real):
            row["sheet"], row["sheet_real_body"] = str(files[hold.id]), str(png)
            shown |= {blocking.sha(prog, p) for p, r in zip(prog["poses"], row["poses"]) if not r["errors"]}
        _dump(_pose_shown(cfg, spec.clip), sorted(shown))
    return res


def poses_missing(cfg: Config, path: Path) -> list[str]:
    """每个 variant 的姿势还差什么（没写、没看图、有 errors、成品没经过）。空列表 = 可以往下走。"""
    from animgen.tools import blocking, program
    from animgen.tools.generators import ProgramGenerator

    spec = MotionSpec.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
    f = _pose_shown(cfg, spec.clip)
    shown = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    out = []
    for i, prog in enumerate(ProgramGenerator.programs(spec)):
        bad = blocking.ready(prog, shown)
        if not bad and prog.get("tracks"):
            bad = program.validate(prog) or blocking.drift_lines(blocking.drift(prog, program.build(prog, f"v{i}")))
        out += [f"variant {i}：{x}" for x in bad]
    return out


def poses_connect(cfg: Config, path: Path) -> dict[str, Any]:
    """姿势都看过、没有 errors，就给还没有 tracks 的 variant 写轨道草稿。已经写了 tracks 的不动。"""
    from animgen.tools import blocking

    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    bad = poses_missing(cfg, path)
    if bad:
        return {"problems": bad}
    done = []
    vs = raw["program"].get("variants") or [raw["program"]]
    for i, v in enumerate(vs):
        if not v.get("tracks"):
            full = {"frames": raw.get("frames", 60), "loop": raw.get("loop", False), **v}
            new = blocking.connect(full, raw.get("end_pose", "idle_default") is not None)
            v.update({k: new[k] for k in ("tracks", "keep") if k in new})
            done.append(i)
    if done:
        _dump(Path(path), raw)
    return {"problems": [], "connected": done,
            "next": "草稿里所有轨道同一帧到位，直接用一定机械。按 animgen-poses 第 3 步写节奏、错开、弧线，再 animgen program check"}


def preview(cfg: Config, spec_path: Path, seed: int = 0, verbose: bool = True, autofix: bool = False,
            only: list[int] | None = None) -> dict[str, Any]:
    """only：只截这几个候选（序号），先用方块人预览筛过时用；其余候选照样存盘，不截帧。"""
    def say(*a):
        if verbose:
            print("[animgen]", *a, flush=True)

    spec = MotionSpec.from_dict(json.loads(Path(spec_path).read_text(encoding="utf-8")))
    out = cfg.resolve("out_dir") / spec.clip
    lib = Library(cfg.resolve("library_dir"))
    studio = make_studio(cfg.studio)
    gens = make_generators(cfg.generators, studio)
    gen = route(gens, spec, cfg.generators)
    n_frames = int(cfg.pipeline.get("frames_per_body", 6))
    sampling = cfg.pipeline.get("sampling", "uniform")
    side = cfg.pipeline.get("side", False)
    timing: dict[str, float] = {}
    from animgen.tools.pose_goal import palm_hint

    hint = palm_hint(json.loads(Path(spec_path).read_text(encoding="utf-8")))
    if hint:
        say(f"⚠ {hint}")
    for row in [] if gen.name == "program" else pose_check.check_spec(json.loads(Path(spec_path).read_text(encoding="utf-8"))):
        for prob in row["problems"]:
            say(f"⚠ keypose {row['variant']} 第 {row['frame']} 帧：{prob}（用 animgen pose solve 重算手臂朝向）")

    t0 = time.time()
    cands = gen.generate(spec, spec.n_candidates, seed=seed)
    timing["generate_s"] = round(time.time() - t0, 2)
    say(f"{gen.name} 出了 {len(cands)} 个候选")

    from animgen.tools.motion_ops import conform

    poses = load_spec_poses(cfg, spec)
    from animgen.tools.force_layer import auto_plan

    raw = {}
    if auto_plan(spec):  # 力度层接在没转过手臂的版本上：它自己定出手路线，先转手臂会改掉评审验证过的结果
        bare = dataclasses.replace(spec, conform={**spec.conform, "clear_arms": False})
        raw = {c.id: conform(c, bare, poses) for c in cands}
    cands = [conform(c, spec, poses) for c in cands]
    checks = {c.id: hard_check(c, spec, cfg.hard_check, lib.root) for c in cands}
    for c in cands:
        _dump(out / "candidates" / f"{c.id}.json", c.to_dict())
        say(c.id, c.meta.get("conform", ""), "| 硬指标", "通过" if checks[c.id].ok else "不通过",
            [i.check for i in checks[c.id].issues])

    from animgen.tools.diversity import diversity

    div = diversity(cands)
    if div["summary"]:
        say("候选差异：手轨迹平均差 {mean} stud（最像的一对 {min}）".format(**div["summary"]["hand_stud"]),
            "| 关节平均差 {mean}°（最小 {min}°）".format(**div["summary"]["joint_deg"]))
    if only is not None:
        cands = [c for i, c in enumerate(cands) if i in only]
        say("只截帧：", "、".join(c.id for c in cands))
    fix_log: list[dict[str, Any]] = []
    if autofix:
        # 硬指标不过的候选按错误标签表局部修复，最多 3 轮；修好的顶替原候选去截帧
        from animgen.tools.autofix import autofix as run_autofix, load_tag_table

        table = load_tag_table(lib.root)
        new = []
        for c in cands:
            if checks[c.id].ok:
                new.append(c)
                continue
            fixed, lg = run_autofix(c, spec, gen, lambda x: hard_check(x, spec, cfg.hard_check, lib.root),
                                    lambda x: conform(x, spec, poses), table, say=say)
            fix_log.append(lg)
            say(c.id, "自动修复：", lg["status"], lg.get("final", ""))
            if fixed is not None:
                checks[fixed.id] = hard_check(fixed, spec, cfg.hard_check, lib.root)
                _dump(out / "candidates" / f"{fixed.id}.json", fixed.to_dict())
                new.append(fixed)
            else:
                new.append(c)
        cands = new
    cands = _add_force(cands, spec, checks, lambda x: hard_check(x, spec, cfg.hard_check, lib.root), out, say, raw)
    rejected = {c.id: [i.__dict__ for i in checks[c.id].issues] for c in cands if not checks[c.id].ok}
    t0 = time.time()
    caps: dict[str, dict[str, Any]] = {}
    for c in cands:
        if c.id in rejected:
            continue
        caps[c.id] = _capture_one(studio, c, spec, out, n_frames, checks[c.id], sampling, side)
        say("截帧", c.id)
    timing["studio_s"] = round(time.time() - t0, 2)

    state = {"clip": spec.clip, "spec": spec.to_dict(), "generator": gen.name, "seed": seed,
             "sampling": sampling, "side": side, "timing": timing, "candidates": caps, "rejected_by_hard_check": rejected,
             "diversity": div, "autofix": fix_log}
    _dump(out / "preview.json", state)
    task = _write_critic_task(out, spec, state, lib)
    say("评审任务：", task)
    return {"clip": spec.clip, "critic_task": str(task), "reviews_path": str(out / "reviews.json"),
            "rejected_by_hard_check": list(rejected), "autofix": [(x["candidate"], x["status"]) for x in fix_log],
            "candidates": {cid: c["sheet"] or c["frames"] for cid, c in caps.items()}, "timing": timing,
            "diversity": div["summary"]}


def force_version(c, plan: dict[str, Any], mode: str, check):
    """给一个候选套力度层，需要时再把手臂转开。返回 (新候选, 硬指标, 出手帧数)。"""
    from animgen.tools import force_layer as fl

    new, _, chk, n = fl.apply_checked(c, plan, check)
    if mode == "both" or plan["preset"] == "uppercut_right":  # 斩击横过头和胸，上勾拳蓄力贴着身体，套完再把手臂转开
        from animgen.tools.arm_clear import clear_arms

        cleared = clear_arms(new)
        if cleared:
            new.meta["cleared_arms"] = cleared
            chk = check(new)
    return new, chk, n


def _add_force(cands: list, spec: MotionSpec, checks: dict[str, Any], check, out: Path, say,
               raw: dict[str, Any] | None = None) -> list:
    """直拳、上勾拳套力度层后顶替原候选，斩击两版都留（见 force_layer.auto_plan）。套完硬指标不过、或找不到出手帧，就用原候选。
    分数线不变：套了力度层的候选照样要评审过 MIN_SCORE 才会选定。"""
    from animgen.tools import force_layer as fl

    plan = fl.auto_plan(spec)
    if not plan:
        return cands
    mode = plan.pop("mode")
    res = []
    for c in cands:
        if not checks[c.id].ok:
            res.append(c)
            continue
        try:
            new, chk, n = force_version((raw or {}).get(c.id, c), plan, mode, check)
        except (ValueError, ZeroDivisionError, IndexError) as e:
            say(c.id, f"没套力度层：{e}")
            res.append(c)
            continue
        if not chk.ok:
            say(c.id, "套力度层后硬指标不过，用原候选：", [i.check for i in chk.issues if i.severity == "error"])
            res.append(c)
            continue
        checks[new.id] = chk
        _dump(out / "candidates" / f"{new.id}.json", new.to_dict())
        say(new.id, f"套了力度层（{plan['preset']}，出手 {n} 帧）", "顶替原候选" if mode == "replace" else "和原候选一起送评审")
        res += [new] if mode == "replace" else [c, new]
    return res


def _capture_one(studio, c, spec: MotionSpec, out: Path, n_frames: int, chk,
                 sampling: str = "uniform", side: bool = False) -> dict[str, Any]:
    tid = studio.build_keyframe_sequence(c)
    lp = c.meta.get("loop")
    looped = bool(lp) and "error" not in lp
    if looped:  # 循环在一圈里均匀取，本来就从正侧面拍，不另补侧视
        sampling, side = "uniform", False
    elif c.meta.get("tempo"):
        sampling = "events"
    ev = evidence.plan(c, n_frames, sampling)
    if looped:
        ev["frames"] = [round((c.frames - 1) * i / n_frames) for i in range(n_frames)]
        for e in ev["observed"]:
            e["requested_gap"] = min(abs(e["frame"] - i) for i in ev["frames"])
    ev["captured"] = {}
    ev["dynamic"] = dynamic_review.capture(c, out / "captures" / c.id)
    from animgen.tools.protect import hit_frame

    times = [f / c.fps for f in ev["frames"]] if not looped and (sampling == "events" or hit_frame(c) is not None) else None
    from animgen.tools.studio import capture_view, sheet_crop

    view = capture_view(c, looped)
    frames = studio.capture(tid, spec.test_bodies, out / "captures" / c.id, n_frames=n_frames, loop=looped,
                            times=times, trace=ev["captured"], view=view)

    # 图宽控制在约 2560 像素以内：再宽，看图时会被缩小
    sheet = contact_sheet(list(frames.values()), out / "captures" / c.id / "sheet.png",
                          cell_w=min(320, 2560 // max(1, n_frames) - 4), crop=sheet_crop(c, looped, view=view))
    if side:
        extra = ev["side"] = evidence.side_plan(c, ev["observed"])
        folder = out / "captures" / c.id / "side"
        view = capture_view(c, True)
        extra["images"] = studio.capture(tid, spec.test_bodies, folder, side=True, view=view,
                                         times=[f/c.fps for f in extra["frames"]], trace=extra["captured"])
        image = contact_sheet(list(extra["images"].values()), folder / "sheet.png",
                              cell_w=320, crop=sheet_crop(c, loop=True, view=view))
        extra["sheet"] = str(image) if image else None
    strike = {} if looped else _strike_sheets(c, out / "captures" / c.id)
    return {"temp_anim_id": tid, "frames": frames, "evidence": ev, "sheet": str(sheet) if sheet else None, "strike_sheets": strike,
            "duration_s": round(c.frames / c.fps, 2), "source": c.source,
            "source_file": c.meta.get("mixamo_file") or c.meta.get("source_file"), "conform": c.meta.get("conform"),
            "hard_check": [i.__dict__ for i in chk.issues], "metrics": chk.metrics,
            "repaired_from": c.meta.get("repaired_from"), "tempo": c.meta.get("tempo"),
            **({"loop": {k: lp.get(k) for k in ("period_s", "speed", "heading_deg", "match_pose_rad", "seam_extra_deg",
                                                 "footsteps", "window")}} if looped else {"power": _power(c), **_timeline_ref(c)})}


def _strike_sheets(c, out: Path) -> dict[str, str]:
    """方块人总览和出手逐帧图（离线渲染）。没有 Blender 或渲染失败时给空字典，评审照旧看联系表。"""
    from animgen.tools import strike_sheet

    try:
        return {k: str(p) for k, p in strike_sheet.render([c], out)[c.id].items()}
    except (RuntimeError, OSError):
        return {}


def _timeline_ref(c) -> dict[str, Any]:
    """多段时间轴的参考（给评审看，FK 测的）：分段、手速峰落在哪段；以及双手靠近头部的帧占比。"""
    from animgen.tools import timeline

    out: dict[str, Any] = {}
    try:
        segs = timeline.candidate_segments(c)
        if segs:
            out["segments"] = [{k: s[k] for k in ("label", "prompt", "start", "end")} for s in segs]
            out["timing"] = timeline.timing(c, segs)
        out["hands_head"] = timeline.hands_near_head(c)
        out["reach"] = timeline.reach(c)
        from animgen.tools import force_card

        out["force"] = force_card.card(c)
    except Exception:  # noqa: BLE001  参考信息，算不出来就不给
        pass
    return out


def _timeline_lines(c: dict[str, Any]) -> list[str]:
    lines = []
    if t := c.get("tempo"):
        lines.append(f"- 局部调整自 {c['repaired_from']}，窗口 {t['frames']}，"
                     f"原第 {t['event']} 帧姿势现在位于第 {t['to']} 帧。请复查前后动作和脚下接触。")
        if t["tool"] == "strike":
            lines.append(f"- {t['joint']} 前送速度峰值从 {t['before']['stud_s']} 到 "
                         f"{t['selected']['after']['stud_s']} stud/s，仍需看画面判断力度。")
    if c.get("segments"):
        segs = "；".join(f"{s['label']} 第 {s['start']}–{s['end'] - 1} 帧" for s in c["segments"])
        lines.append(f"- 分段（多段描述时间轴）：{segs}")
        t = c.get("timing")
        if t:
            per = "，".join(f"{x['label']} {x['mean_hand_speed']}" for x in t["segments"])
            lines.append(f"- 节奏（FK 参考）：手速峰在第 {t['peak_frame']} 帧，落在 {t['peak_segment']} 段；"
                         f"各段平均手速 {per} stud/s")
    if c.get("force"):
        from animgen.tools import force_card

        lines.append(force_card.line(c["force"]))
    ev = c.get("evidence")
    if ev:
        lines.append(f"- 各列对应动作帧（从 0 开始，按此标注问题） {ev['frames']}")
        if side := ev.get("side"):
            peak = side["peak"]
            lines.append(f"- 侧视补拍 {side['frames']}，{peak['joint']} 手速峰在第 {peak['frame']} 帧，"
                         f"{peak['stud_s']} stud/s。侧视图 {side['sheet'] or side['images']}")
        for event in ev["observed"]:
            kind = {"forward": "相对骨盆最远前伸", "above_head": "高过头中心", "rise": "相对起点上升",
                    "shoulder": "前送窗口内肩高前伸"}[event["kind"]]
            lines.append(f"- FK {event['joint']} {kind} {event['stud']} stud，第 {event['frame']} 帧，"
                         f"最近取样相差 {event['requested_gap']} 帧")
    rc = c.get("reach")
    if rc:
        lines.append("- 手的极限位置（FK 参考，联系表可能漏掉出拳那一瞬）：" + "；".join(
            f"{'右手' if h == 'RightHand' else '左手'}肩高最远前伸 {v['forward']} stud（第 {v['forward_frame']} 帧），"
            f"最高比头中心高 {v['up']} stud（第 {v['up_frame']} 帧）" for h, v in rc.items())
            + "。前伸距离不能证明肘已伸直或打中目标，高位出拳可能被肩高条件排除")
    hh = c.get("hands_head")
    if hh and hh["ratio"] >= 0.1:
        lines.append(f"- 注意：双手同时靠近头部的帧占 {round(hh['ratio'] * 100)}%（最长连续 {hh['longest']} 帧），"
                     f"看是不是抱头、捂脸")
    return lines


def _power(c) -> dict[str, Any] | None:
    """出手力度参考（给评审看，FK 测的）：手速峰值和帧号，出手后有没有急停（impact 节拍），蓄力（windup）有没有。"""
    try:
        from animgen.tools.beats import curves as beat_curves, detect_beats
        cv, bs = beat_curves(c), detect_beats(c)
    except Exception:  # noqa: BLE001  参考信息，算不出来就不给
        return None
    hand, f, v = max(((h, i, x) for h, xs in cv["hand_speed"].items() for i, x in enumerate(xs)), key=lambda t: t[2])
    kinds = {b["kind"] for b in bs}
    return {"peak_hand_speed": round(v, 1), "frame": f, "hand": hand,
            "hard_stop": "impact" in kinds, "windup": "windup" in kinds}


def _power_line(c: dict[str, Any]) -> list[str]:
    lp = c.get("loop")
    if lp:
        steps = "、".join(f"{s['foot'][:-4]}@{s['frame']}" for s in lp.get("footsteps") or []) or "没测到"
        return [f"- 循环（自动找的周期）：一圈 {lp['period_s']} 秒，取自原样本第 {lp['window'][0]}–{lp['window'][1]} 帧，"
                f"首尾差 {round(math.degrees(lp['match_pose_rad']), 1)}°，接缝多出的角加速度 {lp.get('seam_extra_deg')}°/帧²；"
                f"自然速度 {lp['speed']} stud/s，方向偏 {lp['heading_deg']}°；落脚 {steps}。"
                "联系表从侧面拍，6 帧均匀取在一圈里，最后一帧之后接回第一帧"]
    pw = c.get("power")
    if not pw or not (c.get("force") or {}).get("hand", "Hand").endswith("Hand"):  # 打中的不是手，手速只会误导
        return []
    return [f"- 全片手速峰 {pw['peak_hand_speed']} stud/s（{pw['hand']}，第 {pw['frame']} 帧），"
            f"峰后{'有' if pw['hard_stop'] else '没有'}急停，{'有' if pw['windup'] else '没测到'}蓄力。"
            "请对照画面判断峰值发生在准备、出手还是收回阶段。"]


def _write_critic_task(out: Path, spec: MotionSpec, state: dict[str, Any], lib: Library, blind: bool = False) -> Path:
    """blind：任务里不写需求，由调用方另放一个文件，让评审先说看到了什么再打开。"""
    first = next(iter(state["candidates"].values()), {}).get("frames", {})
    n_per_row = len(next(iter(first.values()))) if first else 0
    lines = ["# 评审任务" if blind else f"# 评审任务：{spec.clip}", "",
             f"类别 {spec.category}，{spec.fps}fps" if blind else
             f"需求（用户原句）：{spec.request or spec.text}（类别 {spec.category}，spec 要求 {spec.frames} 帧 @ {spec.fps}fps）。"
             "原句里的特效后面才加，这里只评身体动作", "",
             "每个候选一张联系表：每行是一种体型（" + "、".join(spec.test_bodies) + "），从左到右是时间，" +
             (f"每行 {n_per_row} 帧均匀取在一圈循环里（侧面拍），最后一帧之后接回第一帧。" if spec.loop else
              f"每行 {n_per_row} 帧，按事件取样，间距不等，请用各候选列出的实际帧号。"
              if state.get("sampling") == "events" or any(c.get("tempo") for c in state["candidates"].values()) else
              f"每行 {n_per_row} 帧取自整段动作（首帧到末帧），间距大致均匀，实际帧号见各候选。"), ""]
    if any(t.get("mode") == "offline" for c in state["candidates"].values() for t in ((c.get("evidence") or {}).get("captured") or {}).values()):
        lines += ["图是离线渲染的，不是游戏画面：体型、姿势和机位同 Studio，没有皮肤和表情。左肢蓝、右肢橙，头上黑块是脸的朝向，"
                  "地面一格 2 stud，圆影在臀部正下方（离地越高，人和圆影越分开）。只评动作，不为材质扣分。", ""]
    for cid, c in state["candidates"].items():
        img = c["sheet"] or ", ".join(p for ps in c["frames"].values() for p in ps)
        extra = c.get("strike_sheets") or {}
        shots = ([f"- 出手逐帧图（先看这张）：{extra['strike']}"] if "strike" in extra else []) + \
                ([f"- 方块人总览（带帧号）：{extra['overview']}"] if "overview" in extra else [])
        lines += [f"## {cid}", f"- 时长 {c['duration_s']} 秒；来源 {c['source']} {c['source_file'] or ''}",
                  f"- 硬指标：{c['hard_check'] or '无问题'}", *_power_line(c), *_timeline_lines(c), f"- 图：{img}", *shots, ""]
    lines += dynamic_review.task_section(out, state["candidates"])
    from animgen.tools.autofix import load_tag_table

    act = {"repair": "自动局部修复", "reject": "淘汰", "ignore": "只记录"}
    tags = load_tag_table(lib.root)["tags"]
    lines += ["## Rubric", "", lib.rubric(spec.category), "",
              "## 错误标签（只能从这里选，写进 tags，带帧段）", "",
              *[f"- `{k}`：{v['label']}（{'单项可局部调整，失败则淘汰' if v.get('local_tool') else act[v['action']]}）" for k, v in tags.items() if v["source"] != "auto"],
              "", "局部调整每次只处理一个问题，按当前动作实际帧号填写。以下只示范格式。", "",
              '- 将第 30 帧姿势移到第 27 帧 `{"tag":"timing_off","frames":[18,42],"event":30,"to":27}`',
              '- 保持出拳到位帧并加快前送 `{"tag":"weak_strike","frames":[18,38],"event":30,"joint":"RightHand"}`',
              "左右手分别用 LeftHand、RightHand。没有可靠事件帧时不要猜。变速版只复评，不叠加变速。",
              "", "硬指标的标签（joint_flip、foot_slide 等）会自动加上，不用重复写。", "",
              *(["带“分段”的候选是按多段描述时间轴生成的：对着联系表的时间位置检查每段有没有做它那段描述的动作，"
                 "出手（手速峰）应落在出手那段。段界处的停顿、跳变也要看。某段没做到用 `pose_not_reached`（带那段的帧），"
                 "整体节奏错位用 `timing_off`。", ""]
                if any(c.get("segments") for c in state["candidates"].values()) else []),
              "## 输出", "", f"把下面格式的 JSON 写进 `{out / 'reviews.json'}`，然后运行 `animgen rank {spec.clip}`：",
              "", REVIEW_FORMAT, ""]
    p = out / "critic_task.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def rank(cfg: Config, clip: str, reviews_path: Path | None = None, reviewer: str = "") -> dict[str, Any]:
    out = cfg.resolve("out_dir") / clip
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    rp = reviews_path or out / "reviews.json"
    data = json.loads(Path(rp).read_text(encoding="utf-8"))
    reviews = data["reviews"] if isinstance(data, dict) else data
    caps = state["candidates"]
    # autofix 淘汰或顶替掉的候选：它们的旧评审可以留在 reviews.json 里（animgen auto 合并评审），排序时跳过
    gone = set(state.get("eliminated", {}))
    reviews = [r for r in reviews if r["candidate_id"] not in gone or r["candidate_id"] in caps]
    unknown = [r["candidate_id"] for r in reviews if r["candidate_id"] not in caps]
    if unknown:
        raise SystemExit(f"reviews 里有不存在的候选：{unknown}")
    missing = [cid for cid in caps if cid not in {r["candidate_id"] for r in reviews}]
    if missing:
        raise SystemExit(f"reviews 漏了候选：{missing}")
    from animgen.tools.autofix import load_tag_table, validate_tags

    table = load_tag_table(cfg.resolve("library_dir"))
    bad = [e for r in reviews for e in validate_tags(r.get("tags", []), table)]
    if bad:
        raise SystemExit("reviews 里的标签有问题：\n- " + "\n- ".join(bad))
    reviews = sorted(reviews, key=lambda r: float(r["score"]), reverse=True)
    ranking = [{"rank": i + 1, "candidate_id": r["candidate_id"], "score": float(r["score"]),
                "notes": list(r.get("notes", [])), "tags": list(r.get("tags", [])), **{k: caps[r["candidate_id"]][k] for k in
                                                       ("source_file", "duration_s", "temp_anim_id", "sheet", "frames", "hard_check")}}
               for i, r in enumerate(reviews)]
    result = {"clip": clip, "status": "waiting_for_pick", "text": state["spec"]["text"],
              "generator": state["generator"], "reviewer": reviewer or data.get("reviewer", ""),
              "timing": state["timing"], "ranking": ranking}
    _dump(out / "ranking.json", result)
    _write_review_page(out, result)
    return result


def pair_candidates(cfg: Config, clip: str, min_score: float) -> list[str]:
    """哪些候选要两两比较：攻击类动作里，评审分过线、没有 repair / reject 标签、有出手逐帧图、
    而且分数和其中最高的差不到 pairwise.CLOSE 的，按分数取前几个。
    不到 2 个就不用比（返回空列表）。"""
    from animgen.tools import pairwise
    from animgen.tools.autofix import load_tag_table

    out = cfg.resolve("out_dir") / clip
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    if state["spec"].get("category") != "combat":
        return []
    known = load_tag_table(cfg.resolve("library_dir"))["tags"]
    ranking = json.loads((out / "ranking.json").read_text(encoding="utf-8"))["ranking"]
    ok = [r["candidate_id"] for r in sorted(ranking, key=lambda r: -r["score"])
          if r["score"] >= min_score
          and not any(known.get(t.get("tag"), {}).get("action") in ("repair", "reject") for t in r["tags"])
          and (state["candidates"][r["candidate_id"]].get("strike_sheets") or {}).get("strike")]
    score = {r["candidate_id"]: r["score"] for r in ranking}
    ok = [c for c in ok if score[c] > score[ok[0]] - pairwise.CLOSE][:pairwise.MAX_CANDIDATES]
    return ok if len(ok) > 1 else []


def make_pairs(cfg: Config, clip: str, ids: list[str]) -> list[Path]:
    from animgen.tools import pairwise

    out = cfg.resolve("out_dir") / clip
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    return pairwise.make({c: state["candidates"][c]["strike_sheets"]["strike"] for c in ids}, state["spec"]["text"],
                         out / "pairs", seed=int(state.get("seed") or 0))


def rank_pairs(cfg: Config, clip: str) -> dict[str, Any]:
    """汇总两两比较，把比过的候选按结果重排，写回 ranking.json（评审分不改）。投票没写完抛 ValueError。"""
    from animgen.tools import pairwise

    out = cfg.resolve("out_dir") / clip
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    result = json.loads((out / "ranking.json").read_text(encoding="utf-8"))
    by = {r["candidate_id"]: r for r in result["ranking"]}
    from animgen.datatypes import Candidate
    from animgen.tools.strike_sheet import kick_foot

    def force(c: str) -> float:  # 力度分只有出手的是手才有，踢腿、肩撞打平时只看评审分
        f = out / "candidates" / f"{c}.json"
        if f.exists() and kick_foot(Candidate(**json.loads(f.read_text(encoding="utf-8")))):
            return 0.0
        return float((state["candidates"][c].get("force") or {}).get("score") or 0.0)

    tie = {c: (force(c), r["score"]) for c, r in by.items()}
    res = pairwise.tally(out / "pairs", tie)
    gone = [c for c in res["order"] if c not in by]
    if gone:
        raise ValueError(f"比较过的候选已经不在排名里，要重新出比较任务：{gone}")
    rest = [r for r in result["ranking"] if r["candidate_id"] not in res["points"]]
    ranking = [{**by[c], "pair_points": res["points"][c]} for c in res["order"]] + rest
    result["ranking"] = [{**r, "rank": i + 1} for i, r in enumerate(ranking)]
    result["pairwise"] = {k: res[k] for k in ("points", "agreement", "first_shown_wins")}
    _dump(out / "pairs" / "result.json", res)
    _dump(out / "ranking.json", result)
    _write_review_page(out, result)
    return result


def _write_review_page(out: Path, result: dict[str, Any]) -> None:
    lines = [f"# {result['clip']}：请挑一个", "", f"动作：{result['text']}", "",
             f"来源：{result['generator']}；排序：{result['reviewer'] or 'agent'}", "",
             f"挑好后运行 `animgen pick {result['clip']} <candidate_id>`，或者直接告诉 agent 编号。", ""]
    for r in result["ranking"]:
        lines += [f"## 第 {r['rank']} 名 · {r['candidate_id']} · {r['score']:.2f}", "",
                  f"来源文件：{r['source_file']}；时长 {r['duration_s']} 秒；Studio 临时 ID：`{r['temp_anim_id']}`", ""]
        lines += [f"- {n}" for n in r["notes"]] + [""]
        if r.get("sheet"):
            lines += [f"![]({Path(r['sheet']).relative_to(out).as_posix()})", ""]
    (out / "review.md").write_text("\n".join(lines), encoding="utf-8")


def pick(cfg: Config, clip: str, candidate_id: str, note: str = "") -> dict[str, Any]:
    out = cfg.resolve("out_dir") / clip
    ranking = json.loads((out / "ranking.json").read_text(encoding="utf-8"))
    ids = [r["candidate_id"] for r in ranking["ranking"]]
    if candidate_id not in ids:
        raise SystemExit(f"{candidate_id} 不在候选里：{ids}")
    rec = {"clip": clip, "picked": candidate_id, "agent_rank": ids.index(candidate_id) + 1, "note": note,
           "t": time.strftime("%Y-%m-%d %H:%M:%S")}
    _dump(out / "picked.json", rec)
    return rec


def check(cfg: Config) -> list[tuple[bool, str]]:
    res: list[tuple[bool, str]] = []
    from animgen.tools.mixamo import blender_cmd
    from animgen.tools.studio import client_kind

    try:
        res.append((True, f"Blender：{blender_cmd('box_sheet.py', [], cfg.generators.get('mixamo', {}).get('blender'))[0]}"))
    except RuntimeError as e:
        res.append((False, str(e)))
    if "mixamo" in cfg.generators.get("enabled", []):
        n = len(list((REPO_ROOT / cfg.generators.get("mixamo", {}).get("dir", "library/mixamo_raw")).glob("*.fbx")))
        need = default_generator(cfg.generators) == "mixamo"
        res.append((n > 0 or not need, f"Mixamo 库：{n} 个 FBX" + ("" if need else "（默认流程用不到）")))
    kind = client_kind(cfg.studio)
    if kind == "offline":
        res.append((True, "截帧：离线渲染（不用 Studio）。写动作、评审、返工都能跑"))
        from animgen.tools.offline_fx import find_luau

        try:
            res.append((True, f"特效：离线预览（{find_luau(cfg.studio.get('luau'))}），评审、实测和发布要换到装了 Studio 的 Mac"))
        except RuntimeError as e:
            res.append((False, str(e)))
    if kind == "mcp":
        try:
            s = make_studio(cfg.studio)
            s.mcp  # noqa: B018  连接并检查 place 白名单
            res.append((True, f"Studio：已连接 {s.mcp.studio_id}，place 在白名单里"))
            s.mcp.close()
        except Exception as e:  # noqa: BLE001
            res.append((False, f"Studio：{e}"))
    return res


# --------------------------------------------------------------------------- 第 3 步：特效和程序化修饰
VFX_FORMAT = """{
  "candidate": "<候选 id，省略时用 picked.json，再没有就用排名第一>",
  "markers": [{"name": "cast", "frame": 36}],
  "effects": [
    {"marker": "cast", "template": "element_burst", "attach": "RightHand", "params": {"count": 60}},
    {"marker": "cast", "template": "glow", "attach": "RightHand", "params": {"duration": 0.6}}
  ],
  "procedural": [
    {"layer": "foot_plant"},
    {"layer": "look_at", "params": {"target": "enemy", "offset": [0, 1.8, -6], "weight": 0.5}},
    {"layer": "hand_reach", "params": {"side": "Right", "target": "enemy", "offset": [1.0, 1.7, -2.4],
                                       "window": {"start": "swing", "peak": "cast", "release": 38, "finish": 44}}}
  ]
}"""

PROCEDURAL_LAYERS = {
    "root_fit": {"clearance", "fps", "air"},  # 导出时自动加，不用手写
    "contact_fit": {"fps", "hands", "knees", "back", "strike"},  # 同上
    # contacts 由导出时自动加（只给加过力度层的动作），不用手写
    "foot_plant": {"contacts", "snap", "release", "step", "step_time", "step_height", "fast", "blend", "hip", "hip_max"},
    "look_at": {"target", "offset", "weight", "smooth", "chain_root", "max_angle", "window"},
    "hand_reach": {"side", "target", "offset", "window", "weight", "smooth", "pole"},
}


_LUAU_KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local",
                  "nil", "not", "or", "repeat", "return", "then", "true", "until", "while", "continue"}


def _to_luau(v: Any, ind: str = "") -> str:
    """JSON 值 → Luau 字面量（导出特效计划用）。"""
    if isinstance(v, dict):
        if not v:
            return "{}"
        inner = ind + "\t"
        items = []
        for k, x in v.items():
            key = k if (k.isidentifier() and k.isascii() and k not in _LUAU_KEYWORDS) else f'["{k}"]'
            items.append(f"{inner}{key} = {_to_luau(x, inner)},")
        return "{\n" + "\n".join(items) + f"\n{ind}}}"
    if isinstance(v, list):
        if not v:
            return "{}"
        inner = ind + "\t"
        return "{\n" + "\n".join(f"{inner}{_to_luau(x, inner)}," for x in v) + f"\n{ind}}}"
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "nil"
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(v, ensure_ascii=False)


def _vfx_candidate(out: Path, plan: dict[str, Any]) -> str:
    if plan.get("candidate"):
        return plan["candidate"]
    if (out / "picked.json").exists():
        return json.loads((out / "picked.json").read_text(encoding="utf-8"))["picked"]
    return json.loads((out / "ranking.json").read_text(encoding="utf-8"))["ranking"][0]["candidate_id"]


def validate_vfx_plan(plan: dict[str, Any], frames: int, templates: list[str]) -> list[str]:
    errs = []
    names = set()
    for m in plan.get("markers", []):
        if m["name"] in names:
            errs.append(f"marker 名重复 {m['name']}")
        names.add(m["name"])
        if not 0 <= int(m["frame"]) < frames:
            errs.append(f"marker {m['name']} 帧号 {m['frame']} 超出 0–{frames - 1}")
    for e in plan.get("effects", []):
        if e.get("marker") not in names:
            errs.append(f"特效 {e.get('template')} 用了不存在的 marker {e.get('marker')}")
        if e.get("template") not in templates:
            errs.append(f"没有特效模板 {e.get('template')}（有：{templates}）")
    errs += validate_procedural(plan.get("procedural", []), names, frames)
    return errs


def validate_procedural(layers: list[dict[str, Any]], markers: set[str], frames: int) -> list[str]:
    """程序化修饰层的参数检查（运行时见 studio/src/ProceduralLayers.luau）。"""
    errs = []

    def frame_ref(v: Any, where: str) -> None:
        if isinstance(v, bool) or not isinstance(v, (int, str)):
            errs.append(f"{where} 要写 marker 名或帧号，现在是 {v!r}")
        elif isinstance(v, str) and v not in markers:
            errs.append(f"{where} 用了不存在的 marker {v}")
        elif isinstance(v, int) and not 0 <= v < frames:
            errs.append(f"{where} 帧号 {v} 超出 0–{frames - 1}")

    for L in layers:
        kind, params = L.get("layer"), L.get("params") or {}
        if kind not in PROCEDURAL_LAYERS:
            errs.append(f"不认识的程序化修饰 {kind}（有 {'、'.join(PROCEDURAL_LAYERS)}）")
            continue
        extra = set(params) - PROCEDURAL_LAYERS[kind]
        if extra:
            errs.append(f"{kind} 不认识的参数 {sorted(extra)}")
        if kind in ("look_at", "hand_reach") and not (params.get("target") or params.get("offset")):
            errs.append(f"{kind} 要写 target（游戏传入的目标名）或 offset（以角色根为原点的点，-Z 前方）")
        if "offset" in params and not (isinstance(params["offset"], list) and len(params["offset"]) == 3):
            errs.append(f"{kind} 的 offset 要是 [x, y, z]")
        if kind == "hand_reach":
            if params.get("side", "Right") not in ("Left", "Right"):
                errs.append(f"hand_reach 的 side 只能是 Left 或 Right")
            win = params.get("window")
            if not isinstance(win, dict) or not {"start", "peak", "finish"} <= set(win):
                errs.append("hand_reach 要写 window：{start, peak, release?, finish}（marker 名或帧号）")
        win = params.get("window")
        if isinstance(win, dict):
            for k in ("start", "peak", "release", "finish"):
                if k in win:
                    frame_ref(win[k], f"{kind}.window.{k}")
    return errs


def vfx(cfg: Config, *args: Any, **kw: Any) -> dict[str, Any]:
    """见 _vfx。Studio 的镜头、时间轴、playtest 只有一份，几个作者同时跑时整条命令排队；离线预览各跑各的。"""
    from animgen.tools.offline_studio import NEED_STUDIO
    from animgen.tools.studio import client_kind

    if client_kind(cfg.studio) == "offline":
        if kw.get("playtest") or len(args) > 3 and args[3]:
            raise SystemExit(NEED_STUDIO)
        try:
            return _vfx(cfg, *args, **kw)
        except RuntimeError as e:
            raise SystemExit(str(e)) from None
    with contextlib.nullcontext() if cfg.studio.get("client") == "fake" else studio_lock():
        return _vfx(cfg, *args, **kw)


def _vfx(cfg: Config, clip: str, elements: list[str] | None = None, bodies: list[str] | None = None,
        playtest: bool = False, verbose: bool = True, ground: str = "flat", draft: bool = False,
        shots: list[int] | None = None) -> dict[str, Any]:
    """draft：作者边写边看，只截 Masculine 的两个机位（shots 指定帧号），不导出、不查同步。
    读 agent 写的 out/<clip>/vfx.json：搭带 marker 的 KeyframeSequence，编辑模式挂特效逐帧播放截图，
    检查 marker 触发时刻；--playtest 时再在 playtest 里检查程序化修饰。导出 out/<clip>/export/。"""
    from animgen.datatypes import Candidate

    def say(*a):
        if verbose:
            print("[animgen]", *a, flush=True)

    out = cfg.resolve("out_dir") / clip
    plan_path = out / "vfx.json"
    shared = cfg.resolve("library_dir") / "vfx_plans" / f"{clip}.json"
    if not plan_path.exists() and shared.exists():
        # 进 git 的特效计划（比如在 PC 上写好、到 Mac 上跑 Studio）：复制到 out/ 再用
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text(shared.read_text(encoding="utf-8"), encoding="utf-8")
        say("用 library/vfx_plans 里的特效计划：", shared)
    if not plan_path.exists():
        raise SystemExit(f"先写 {plan_path}，格式：\n{VFX_FORMAT}")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    raw = plan
    plan, recipe_errs = expand_recipes(plan, cfg.resolve("library_dir") / "vfx_recipes")
    if recipe_errs:
        raise SystemExit("vfx.json 有问题：\n- " + "\n- ".join(recipe_errs))
    cid = _vfx_candidate(out, plan)
    cand = Candidate(**json.loads((out / "candidates" / f"{cid}.json").read_text(encoding="utf-8")))
    lib = Library(cfg.resolve("library_dir"))
    if retimed(cand) and not plan.get("candidate"):
        raise SystemExit(f"请核对变速后的 marker 并在 vfx.json 明确指定 candidate 为 {cid}")
    if (out / "picked.json").exists():
        picked = json.loads((out / "picked.json").read_text())["picked"]
        selected_path = out / "candidates" / f"{picked}.json"
        if picked != cid and selected_path.exists():
            meta = json.loads(selected_path.read_text()).get("meta", {})
            if meta.get("retime", {}).get("old_to_new") and meta.get("repaired_from") == cid:
                raise SystemExit(f"特效仍指向变速前的候选，请核对 vfx_drafts/{picked}.json")
    templates = sorted(p.stem for p in (lib.root / "vfx_templates").glob("*.luau") if p.stem[:1].islower())
    errs = validate_vfx_plan(plan, cand.frames, templates)
    if errs:
        raise SystemExit("vfx.json 有问题：\n- " + "\n- ".join(errs))

    signed = copy.deepcopy(plan)  # 导出收据按展开后的 vfx.json 算，不含下面自动加的层
    # 按体型贴地：每个动作都要，自动加在最前面
    from animgen.tools.airborne import air_spans
    from animgen.tools.motion_ops import clearance, contact_track, planted_spans
    plan["procedural"] = [{"layer": "root_fit", "params": {"fps": cand.fps, "clearance": clearance(cand),
                                                            "air": air_spans(cand)}},
                          *(x for x in plan.get("procedural", []) if x.get("layer") not in ("root_fit", "contact_fit"))]
    contact = contact_track(cand)
    if contact:  # 手按胸口、抱臂、跪地、拳头砸地：换体型后按参考体型的接触关系对齐
        plan["procedural"][1:1] = [{"layer": "contact_fit", "params": contact}]
    if "force_layer" in cand.meta:  # 加过力度层的动作前后脚分得开，换体型后后脚会悬空：告诉锁脚哪些帧脚是踩着的
        for x in plan["procedural"]:
            if x.get("layer") == "foot_plant":
                x["params"] = {"contacts": {"fps": cand.fps, **planted_spans(cand)}, **x.get("params", {})}
    if any((cand.meta.get("pivot") or {}).values()):  # 拧脚时锁脚要让开，不然脚中心被锁住，前脚掌反而绕圈
        for x in plan["procedural"]:
            if x.get("layer") == "foot_plant":
                x["params"] = {"pivots": {"fps": cand.fps, **{k[:-4]: v for k, v in cand.meta["pivot"].items()}}, **x.get("params", {})}

    spec = json.loads((out / "preview.json").read_text(encoding="utf-8"))["spec"]
    # 计划写死了元素（冰冻、风刃）就只看那一种；否则跟玩家光环走，看火和水两种
    elements = elements or ([plan["element"]] if plan.get("element") else ["fire", "water"])
    bodies = ["Masculine"] if draft else bodies or ["Masculine", "Block"]
    elements = elements[:1] if draft else elements
    studio = make_studio(cfg.studio)
    tid = studio.build_keyframe_sequence(cand, markers=plan.get("markers", []))
    say("带 marker 的 KeyframeSequence：", tid)

    shot_frames: list[int] = []
    for m in plan.get("markers", []):
        shot_frames += [int(m["frame"]) + d for d in (0, 3, 8)]
    lp = cand.meta.get("loop") or {}
    # 循环动作的最后一帧等于第 0 帧，播放到那里会绕回开头，逐帧推进永远到不了：最多截到倒数第二帧
    last_shot = cand.frames - (2 if lp and "error" not in lp else 1)
    shot_frames = sorted({min(f, last_shot) for f in shot_frames})
    if raw.get("layers"):  # 特效程序：按层的起止挑帧，特效可以比动作长
        shot_frames = fx_program.shot_frames(raw, cand.frames)
    if shots:
        shot_frames = sorted(set(shots))
    vdir = out / ("vfx_draft" if draft else "vfx")
    shutil.rmtree(vdir, ignore_errors=True)
    res = studio.preview_vfx(tid, plan, bodies, elements, vdir, shot_frames, cand.fps, ("front", "game"))
    sheet = _vfx_sheet(res["shots"], vdir / "sheet.png")
    offline = {k: res[k] for k in ("mode", "warnings") if k in res}  # 离线预览才有
    if draft:
        return {"clip": clip, "draft": True, **({"cost": fx_program.cost(raw)} if raw.get("layers") else {}), "sheet": str(sheet) if sheet else None, "sheet_frames": shot_frames,
                "sheet_rows": list(res["shots"]), **offline}

    # 触发时刻：回调里读到的 TimePosition 和 marker 帧号比
    sync: dict[str, list[dict[str, Any]]] = {}
    worst = 0.0
    for key in (f"{el}/{body}" for el in elements for body in bodies):
        rows = evidence.marker_sync(plan.get("markers", []), res["fired"].get(key, []), cand.fps)
        for row in rows:
            worst = max(worst, row["error_frames"] if row["count"] == 1 else 99.0)
        sync[key] = rows
    if offline:  # 模拟里的触发时刻是我们自己定的，不算实测
        worst = None
    say("特效截帧：", sheet, "| 离线预览，marker 同步没有实测" if offline else f"| marker 最大偏差 {worst} 帧")

    proc = None
    moving_loop = bool(lp) and "error" not in lp and lp.get("speed", 0) > 0.5
    if playtest and moving_loop:
        # 走跑循环：让角色真的走起来量锁脚（原地 fade 进出的检查对它没意义）
        proc = studio.locomotion_check({**plan, "_ks_name": cand.id}, bodies[0], float(lp["speed"]),
                                       stance_frac=stance_frac(lp))
        say("走跑锁脚检查：", proc)
    elif playtest and plan.get("procedural"):
        fade = cand.meta.get("fade", {})
        proc = studio.procedural_check(tid, {**plan, "_ks_name": cand.id}, bodies[0], float(fade.get("in", 0.3)),
                                       cand.fps, cand.frames, float(fade.get("out", 0.3)), ground)
        say("程序化修饰检查：", proc)

    # 导出：动作数据 + marker + 特效计划（Luau 表，给 VfxRuntime.bind 用）+ 建议淡入淡出
    exp = out / "export"
    exp.mkdir(parents=True, exist_ok=True)
    fade = cand.meta.get("fade", {})
    bundle = {"clip": clip, "candidate": cid, "fps": cand.fps, "frames": cand.frames, "fade": fade,
              "markers": plan.get("markers", []), "effects": plan.get("effects", []),
              "procedural": plan.get("procedural", []), **({"element": plan["element"]} if plan.get("element") else {})}
    if travel := delivery.travel_path(cand.to_dict()):
        bundle["travel"] = travel
    loop_note = ""
    if lp and "error" not in lp:
        bundle["loop"] = delivery.loop_info(cand.meta)
        loop_note = (f"-- 循环动作：track.Looped = true；"
                     + (f"原地走跑，自然速度 {lp['speed']} stud/s：WalkSpeed 设成接近它（Max 2026-12-21 选定），"
                        "移动时 track:AdjustSpeed(实际速度 / bundle.loop.natural_speed)，实际速度用 Humanoid.Running 的 speed 或根的水平速度，"
                        "不要用 WalkSpeed（实测 WalkSpeed 3.72 时实际只有 3.28）；再 bind foot_plant 把剩下的滑动锁掉\n" if moving_loop else "待机循环，原速播放\n"))
    (exp / f"{clip}.vfx.luau").write_text(
        f"-- {clip}：特效计划，由 animgen vfx 从 vfx.json 生成。用法见 studio/src/VfxRuntime.luau。\n" + loop_note +
        f"-- 程序化修饰（procedural）：ProceduralLayers.bind(track, character, bundle.procedural,\n"
        f"--   {{targets = {{enemy = ...}}, fps = bundle.fps, markers = bundle.markers, fadeOut = {fade.get('out', 0.1)}}})，先 bind 再 Play\n"
        f"-- 播放：track:Play({fade.get('in', 0.1)})，停止：track:Stop({fade.get('out', 0.1)})\n"
        f"return {_to_luau(bundle)}\n", encoding="utf-8")
    _dump(exp / f"{clip}.keyframes.json", {**cand.to_dict(), "markers": plan.get("markers", [])})
    _dump(exp / f"{clip}.bundle.json", bundle)  # animgen publish / game-kit 读这个

    state = {"clip": clip, "candidate": cid, "temp_anim_id": tid, "elements": elements, "bodies": bodies,
             "signature": delivery.signature(clip, out, cand.to_dict(), signed),
             "sync_mode": offline.get("mode") or ("fake" if cfg.studio.get("client") == "fake" else "edit"),
             "shot_frames": shot_frames, "plan": raw, "sync": sync, "max_sync_error_frames": worst,
             "sheet": str(sheet) if sheet else None, "shots": res["shots"], "procedural": proc,
             "export": str(exp), "spec_text": spec.get("text"), "cost": fx_program.cost(raw) if raw.get("layers") else None}
    state["marker_check"] = delivery.check_markers(state, plan)
    _dump(out / "vfx_preview.json", state)
    if shared.exists() or raw.get("layers"):  # 定稿的计划进 git
        _dump(shared, raw)
    return {**{k: state[k] for k in ("clip", "candidate", "marker_check", "max_sync_error_frames", "sheet", "procedural", "cost", "export")}, **offline}


def _vfx_sheet(shots: dict[str, list[str]], out: Path, per_row: int = 6) -> Path | None:
    """特效联系表：一种元素、体型、机位一组，组内每行最多 per_row 格，裁到角色和特效附近。"""
    rows = [ps[i:i + per_row] for ps in fx_program.sheet_rows(shots).values() for i in range(0, len(ps), per_row)]
    return contact_sheet(rows, out, 400, [-0.75, -0.5, 0.75, 0.5])


# ---------------------------------------------------------------------------
def viewer(cfg: Config, clip: str, verbose: bool = True) -> dict[str, Any]:
    """把一个 clip 的所有候选装进测试 place 的候选查看器：重建 KeyframeSequence（配了特效的候选带 marker），
    写 ReplicatedStorage.AnimgenViewer 和 StarterPlayerScripts 里的 LocalScript。之后人在 Studio 里按 Play，
    按数字键切换候选。不保存、不发布。"""
    from animgen.datatypes import Candidate

    out = cfg.resolve("out_dir") / clip
    rank_path = out / "ranking.json"
    ranking = json.loads(rank_path.read_text(encoding="utf-8"))["ranking"] if rank_path.exists() else []
    by_id = {r["candidate_id"]: r for r in ranking}
    cand_files = sorted((out / "candidates").glob("*.json"))
    # 只装最近一次 preview 的那一批（out/ 里会留着之前 seed 的候选），按键顺序才和这一批对得上
    prev = out / "preview.json"
    if prev.exists():
        seed = json.loads(prev.read_text(encoding="utf-8")).get("seed")
        if seed is not None:
            cand_files = [f for f in cand_files if f"_r{seed}_" in f.stem] or cand_files
    if not cand_files:
        raise SystemExit(f"{out / 'candidates'} 里没有候选，先跑 animgen preview")
    vfx_state = out / "vfx_preview.json"
    vfx_cid = json.loads(vfx_state.read_text(encoding="utf-8"))["candidate"] if vfx_state.exists() else None
    plan_file = out / "export" / f"{clip}.vfx.luau"
    plan_luau = plan_file.read_text(encoding="utf-8") if (vfx_cid and plan_file.exists()) else None
    markers = json.loads((out / "vfx.json").read_text(encoding="utf-8")).get("markers", []) if plan_luau else []

    studio = make_studio(cfg.studio)
    cands, fade, duration = [], {"in": 0.2, "out": 0.2}, 0.0
    for f in cand_files:
        cand = Candidate(**json.loads(f.read_text(encoding="utf-8")))
        studio.build_keyframe_sequence(cand, markers=markers if cand.id == vfx_cid else None)
        r = by_id.get(cand.id, {})
        cands.append({"id": cand.id, "label": "_".join(cand.id.rsplit("_", 2)[-2:]), "rank": int(r.get("rank", 0)),
                      "score": float(r.get("score", 0.0))})
        fade = cand.meta.get("fade", fade)
        duration = max(duration, cand.frames / cand.fps)
    config_luau = "return " + _to_luau({"clip": clip, "candidates": cands, "fade": fade, "duration": duration})
    res = studio.install_viewer(clip, config_luau, plan_luau, [c["id"] for c in cands])
    if verbose:
        print("[animgen] 候选查看器已装好：在 Studio 里按 Play，按数字键 1–%d 切换候选，E 切换特效元素" % len(cands),
              flush=True)
    return {"clip": clip, "candidates": [(c["label"], c["rank"], c["score"]) for c in cands],
            "vfx_candidate": vfx_cid, **res}


def repair(cfg: Config, clip: str, cid: str, frames: list[int], prompt: str | None = None,
           verbose: bool = True) -> dict[str, Any]:
    """局部修复：只重生成候选的 [起, 止] 帧段，其余帧保持原样（第 5 步）。修复结果作为新候选
    写进 out/<clip>/candidates/，跑同样的 conform 和硬指标，之后可以照常截帧、评审、配特效。
    Kimodo 的修复要在 PC 上生成（config/animgen.pc.toml）；生成过的结果进 git 后 Mac 上直接读。"""
    from animgen.datatypes import Candidate
    from animgen.tools.hard_check import load_pose
    from animgen.tools.motion_ops import conform

    out = cfg.resolve("out_dir") / clip
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    spec = MotionSpec.from_dict(state["spec"])
    if prompt:
        spec.kimodo = {**spec.kimodo, "repair_prompt": prompt}
    cand = Candidate(**json.loads((out / "candidates" / f"{cid}.json").read_text(encoding="utf-8")))
    lib = Library(cfg.resolve("library_dir"))
    gens = make_generators(cfg.generators, None)
    gen = gens.get(cand.source) or gens.get(spec.router_hint)
    if gen is None:
        raise SystemExit(f"配置里没有启用 {cand.source} 生成器")
    from animgen.tools.autofix import to_source_frames

    if retimed(cand):
        raise SystemExit("变速版与源动作帧号不同，请对原候选执行 repair")
    fixed = gen.repair(cand, to_source_frames(cand, list(frames)), spec)
    poses: dict[str, Any] = {}
    for k, name in (("start", spec.start_pose), ("end", spec.end_pose)):
        if name:
            poses[k], poses[k + "_root"] = load_pose(lib.root, name, with_root=True)
    fixed = conform(fixed, spec, poses)
    chk = hard_check(fixed, spec, cfg.hard_check, lib.root)
    _dump(out / "candidates" / f"{fixed.id}.json", fixed.to_dict())
    if verbose:
        print("[animgen] 修复结果", fixed.id, "| 硬指标", "通过" if chk.ok else "不通过", [i.check for i in chk.issues],
              flush=True)
    return {"candidate": fixed.id, "ok": chk.ok, "issues": [i.__dict__ for i in chk.issues],
            "repair_metrics": fixed.meta.get("repair_metrics")}


def autofix(cfg: Config, clip: str, include_warn: bool = False, max_rounds: int | None = None,
            verbose: bool = True) -> dict[str, Any]:
    """评审之后的修复循环：读 reviews.json 里每个候选的错误标签（加上硬指标），按 library/rubric/error_tags.json
    处理：repair 标签局部修复（最多 max_rounds 轮），reject 标签淘汰。修好的候选截帧后加进 preview.json，
    被顶替或淘汰的移出；之后重新评审（critic_task.md 会更新）。日志写 out/<clip>/autofix.json。"""
    from animgen.datatypes import Candidate
    from animgen.tools.autofix import autofix as run_autofix, load_tag_table, validate_tags
    from animgen.tools.hard_check import load_pose
    from animgen.tools.motion_ops import conform

    def say(*a):
        if verbose:
            print("[animgen]", *a, flush=True)

    out = cfg.resolve("out_dir") / clip
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    spec = MotionSpec.from_dict(state["spec"])
    lib = Library(cfg.resolve("library_dir"))
    table = load_tag_table(lib.root)
    rp = out / "reviews.json"
    reviews = json.loads(rp.read_text(encoding="utf-8"))["reviews"] if rp.exists() else []
    tags_by = {r["candidate_id"]: r.get("tags", []) for r in reviews}
    bad = [e for t in tags_by.values() for e in validate_tags(t, table)]
    if bad:
        raise SystemExit("reviews 里的标签有问题：\n- " + "\n- ".join(bad))
    studio = make_studio(cfg.studio)
    gens = make_generators(cfg.generators, studio)
    gen = gens.get(state["generator"]) or gens.get(spec.router_hint)
    poses: dict[str, Any] = {}
    for k, name in (("start", spec.start_pose), ("end", spec.end_pose)):
        if name:
            poses[k], poses[k + "_root"] = load_pose(lib.root, name, with_root=True)
    check = lambda x: hard_check(x, spec, cfg.hard_check, lib.root)  # noqa: E731
    n_frames = int(cfg.pipeline.get("frames_per_body", 6))
    logs = []
    for cid in list(state["candidates"]):
        tags = tags_by.get(cid, [])
        cand = Candidate(**json.loads((out / "candidates" / f"{cid}.json").read_text(encoding="utf-8")))
        if not tags and check(cand).ok and not include_warn:
            continue
        fixed, lg = run_autofix(cand, spec, gen, check, lambda x: conform(x, spec, poses), table,
                                critic_tags=tags, include_warn=include_warn, max_rounds=max_rounds, say=say,
                                contact_height=cfg.hard_check.get("contact_height", .08))
        logs.append(lg)
        say(cid, "→", lg["status"], lg.get("final", ""))
        if lg["status"] == "passed":
            continue
        state["candidates"].pop(cid, None)
        state.setdefault("eliminated", {})[cid] = lg
        if fixed is not None:
            _dump(out / "candidates" / f"{fixed.id}.json", fixed.to_dict())
            if retimed(fixed):
                from animgen.tools.tempo import vfx_draft

                for path in (out / "vfx.json", lib.root / "vfx_plans" / f"{clip}.json"):
                    if not path.exists():
                        continue
                    try:
                        draft = vfx_draft(json.loads(path.read_text()), fixed)
                        dest = out / "vfx_drafts" / f"{fixed.id}.json"
                        _dump(dest, draft)
                        lg["vfx_draft"] = str(dest)
                    except ValueError as exc:
                        lg["vfx_warning"] = str(exc)
                    break
            state["candidates"][fixed.id] = _capture_one(
                studio, fixed, spec, out, n_frames, check(fixed), state.get("sampling", "uniform"), state.get("side", False))
            say("截帧", fixed.id)
    state.setdefault("autofix", []).extend(logs)
    _dump(out / "preview.json", state)
    _dump(out / "autofix.json", logs)
    task = _write_critic_task(out, spec, state, lib) if state["candidates"] else None
    return {"clip": clip, "results": [(x["candidate"], x["status"], x.get("final")) for x in logs],
            "candidates": list(state["candidates"]), "critic_task": str(task) if task else None}


def stance_frac(lp: dict[str, Any]) -> float:
    """锁脚测量里“站立脚速度”取最慢多少比例的帧：0.8 × 一只脚的触地占比（Kimodo 触地标记），限制在 8%–30%。
    跑步一只脚只着地约 17%，固定取 30% 会把摆腿的帧算进去（2026-12-22）。"""
    duty = [v.count("1") / len(v) for v in (lp.get("contacts") or {}).values() if v]
    return round(max(0.08, min(0.3, 0.8 * min(duty))), 3) if duty else 0.3


def loco_check(cfg: Config, clip: str, repeats: int = 3, body: str = "Masculine", cases: list[str] | None = None,
               recompute: str | None = None, frac: float | None = None, verbose: bool = True) -> dict[str, Any]:
    """走跑循环的锁脚测量，可重复：按选定候选重建 KeyframeSequence（不沿用 Studio 里可能过时的那份），
    在一个 playtest 里跑 repeats 轮，每轮不加 / 加 foot_plant 各一遍，报每项的各轮值和最小 / 平均 / 最大。
    原始采样存在 out/<clip>/locomotion/<时间>/，summary.json 在同一目录。
    recompute=<那个目录>：不进 Studio，用存下的采样按 frac（默认按触地占比）重算。"""
    import time as _time

    from animgen.datatypes import Candidate
    from animgen.tools.studio import MCPStudio, parse_loco_samples, _planted_rate

    out = cfg.resolve("out_dir") / clip
    sel = json.loads((out / "selected.json").read_text(encoding="utf-8"))
    cid = sel.get("candidate") or sel.get("candidate_id") or sel.get("picked")
    cand = Candidate(**json.loads((out / "candidates" / f"{cid}.json").read_text(encoding="utf-8")))
    lp = cand.meta.get("loop") or {}
    if not lp or "error" in lp or lp.get("speed", 0) <= 0.5:
        raise SystemExit(f"{clip} 选定的 {cid} 不是走跑循环，没有锁脚测量可做")
    fr = float(frac) if frac is not None else stance_frac(lp)
    if recompute:
        d = Path(recompute)
        res: dict[str, Any] = {}
        for f in sorted(d.glob("*.txt")):
            name, k, rnd = f.stem.rsplit("_", 2)
            m = _planted_rate(parse_loco_samples(f.read_text(encoding="utf-8")), frac=fr)
            for key in ("Left_stance_speed", "Right_stance_speed", "Left_planted_frac", "Right_planted_frac"):
                res.setdefault(name, {}).setdefault(k, {}).setdefault(key, []).append(m[key])
        for case in res.values():
            for k, kv in case.items():
                for key, vals in kv.items():
                    kv[key] = {"values": vals, "min": min(vals), "mean": round(sum(vals) / len(vals), 3), "max": max(vals)}
        return {"clip": clip, "candidate": cid, "stance_frac": fr, "from": str(d), "cases": res}
    plan = json.loads((cfg.resolve("library_dir") / "vfx_plans" / f"{clip}.json").read_text(encoding="utf-8"))
    studio = make_studio(cfg.studio)
    studio.build_keyframe_sequence(cand, markers=plan.get("markers", []))
    want = cases or ["matched"]
    table = {c[0]: c for c in MCPStudio.LOCO_CASES}
    unknown = [c for c in want if c not in table]
    if unknown:
        raise SystemExit(f"未知情况 {unknown}，可选：{list(table)}")
    run_dir = out / "locomotion" / _time.strftime("%Y%m%d-%H%M%S")
    res = studio.locomotion_check({**plan, "_ks_name": cand.id}, body, float(lp["speed"]),
                                  cases=[table[c] for c in want], stance_frac=fr, repeats=repeats, samples_dir=run_dir)
    res.update({"clip": clip, "candidate": cid, "dir": str(run_dir)})
    run_dir.mkdir(parents=True, exist_ok=True)
    _dump(run_dir / "summary.json", res)
    if verbose:
        for name, r in res.get("cases", {}).items():
            for k, sp in r.get("spread", {}).items():
                ls, rs = sp["Left_stance_speed"], sp["Right_stance_speed"]
                print(f"[animgen] {name} {k}: 站立脚速度 左 {ls.get('min')}–{ls.get('max')}（均 {ls.get('mean')}），"
                      f"右 {rs.get('min')}–{rs.get('max')}（均 {rs.get('mean')}） stud/s，{res['rounds']} 轮", flush=True)
    return res


def force(cfg: Config, clip: str, candidate: str, opts: dict[str, Any], do_layer: bool = True, do_retime: bool = True,
          suffix: str = "_force", **keys: int | None) -> dict[str, Any]:
    """给已有候选补力度（tools/force_layer.py），存成新候选，报前后对比和硬指标。有这个候选的特效计划时，
    把 marker 换成新帧号写到 out/<clip>/vfx<后缀>.json，不覆盖原计划。"""
    from animgen.datatypes import Candidate
    from animgen.tools import force_layer as fl

    out, lib = cfg.resolve("out_dir") / clip, cfg.resolve("library_dir")
    cand = Candidate(**json.loads((out / "candidates" / f"{candidate}.json").read_text(encoding="utf-8")))
    spec = MotionSpec.from_dict(json.loads((lib / "specs" / f"{clip}.json").read_text(encoding="utf-8")))
    if spec.loop:
        raise SystemExit("循环动作不做力度处理：变速和迈步会破坏首尾衔接")
    new, warp, chk, used = fl.apply_checked(cand, opts, lambda c: hard_check(c, spec, cfg.hard_check, lib),
                                            suffix=suffix, do_layer=do_layer, do_retime=do_retime, **keys)
    _dump(out / "candidates" / f"{new.id}.json", new.to_dict())
    k = fl.find_keys(cand, **keys)
    k2 = fl.Keys(**{**k.__dict__, "launch": k.impact - used}) if do_retime else k
    res: dict[str, Any] = {"candidate": new.id, "hard_check_ok": chk.ok, "keys": k.__dict__, "strike_frames": used,
                           "issues": [i.__dict__ for i in chk.issues if i.check not in ("start_pose", "end_pose")],
                           "before": fl.measure(cand, k), "after": fl.measure(new, k2)}
    short = new.meta.get("force_layer", {}).get("leg_short", 0)
    if short > 0.02:
        res["warning"] = f"有帧腿够不到脚的锁定位置，差 {short} stud：减小 shift / step，或关掉 own_feet"
    for p in (out / "vfx.json", lib / "vfx_plans" / f"{clip}.json"):
        if warp and p.exists():
            plan = json.loads(p.read_text(encoding="utf-8"))
            if plan.get("candidate") in (None, candidate):
                plan = {**fl.remap(plan, warp), "candidate": new.id}
                _dump(out / f"vfx{suffix}.json", plan)
                res["vfx_plan"] = str(out / f"vfx{suffix}.json")
                break
    return res
