"""命令行入口。这些命令是给 agent（Claude Code / Codex / Antigravity）调用的工具，本身不调用任何大模型。

  animgen auto start <spec.json>... [--seed N] 全自动主入口：出候选（Mac 上经 PC 队列）→ 自动修复 → 截帧 → 等评审
  animgen auto next <clip>...                评审写好后推进：排序 → 按评审标签修复 → 自动选定 → 写 selected.json → 等特效 → done
  animgen auto status [<clip>...]            各 clip 的状态和下一步
  animgen worker [--once]                    PC 上跑：处理 Mac 经 git 队列发来的 Kimodo 生成和修复任务
  animgen check                              检查 Blender、动作库、Studio 连接
  animgen context "<需求>"                    写 spec 用的参考（相似 spec、rubric、姿势、动作库）
  animgen mesh [spec.json] [--patch FILE] [--out DIR] [--no-render]   参数化建模、局部改稿和 GLB 回读
  animgen bench list|run|score|trace|compare       任务、回归、独立验收和配对比较
  animgen trial [--out DIR]                   生成 Emberfall 本地战斗试玩场景
  animgen dynamic motion A.json [B.json] --out DIR [--holds FILE]  逐帧复核、同步对比、掌向检查
  animgen dynamic play RECORDING --out DIR    复核本地试玩录像和时间戳
  animgen dynamic bodies A.json --studio-name NAME --frame N [--radius 3] --out DIR  三体型窗口
  animgen dynamic fix A.json [--spec FILE] [--holds FILE] --out DIR   生成手腕折返修复建议并复核
  animgen dynamic contact A.json [--spec FILE] [--wrist] --out DIR  脚底穿地修正，可联动腕部返工
  animgen dynamic ground-check A.json B.json --studio-name NAME --frame N --out DIR  三体型脚底实测
  animgen geode [prop.json] [--hand Right|Left] [--studio]  生成本地试玩场景和脚本，可选编辑模式实拍
  animgen preview <spec.json>... [--seed N]  出候选 → 硬指标 → Studio 截帧 → 联系表 → 评审任务
  animgen rank <clip> [--reviews FILE]       读 agent 写的 reviews.json，出 ranking.json 和 review.md
  animgen pick <clip> <candidate_id>         记录人挑的结果
  animgen edit <clip> <candidate> --op reach|plant --joint JOINT --window LO HI --hold A B [--target X Y Z] [--studio]
  animgen repair <clip> <candidate> --frames A B [--prompt ...]
                                             局部修复：只重生成 A–B 帧，其余帧不变（Kimodo 在 PC 上生成）
  animgen autofix <clip>... [--include-warn] 按错误标签（评审 + 硬指标）自动局部修复，最多 3 轮，不过就淘汰
  animgen vfx-auto <clip>                    从选定动作找节拍（蓄力、出手、受击、高潮、落地……），按规则选特效配方，
                                             写特效计划草稿 library/vfx_plans/<clip>.json（不需要 Studio）
  animgen vfx <clip> [--element fire] [--playtest [--ground step]]
                                             按 out/<clip>/vfx.json 挂特效截帧、查 marker 同步、导出；
                                             --playtest 时在 playtest 里查程序化修饰（脚贴地、看向、手部到位）
  animgen viewer <clip>                      把候选装进测试 place，在 Studio 里按 Play 后按数字键切换着看
所有命令都接受 --config（默认 config/animgen.toml；测试用 config/animgen.fake.toml）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from animgen import benchmark, steps
from animgen.config import DEFAULT_CONFIG, load_config


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="animgen", description="Infinity Elements 动作量产工具链（agent 调用）")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="检查环境")
    au = sub.add_parser("auto", help="全自动状态机")
    au.add_argument("action", choices=["start", "next", "status"])
    au.add_argument("items", nargs="*", help="start：spec 文件；next/status：clip 名")
    au.add_argument("--seed", type=int, default=0)
    wk = sub.add_parser("worker", help="PC 端队列 worker")
    wk.add_argument("--once", action="store_true")
    wk.add_argument("--poll", type=float, default=10)
    c = sub.add_parser("context", help="写 spec 用的参考")
    c.add_argument("request")
    benchmark.register(sub)
    dynamic = sub.add_parser("dynamic", help="动态评审与离线回放")
    modes = dynamic.add_subparsers(dest="mode", required=True)
    motion = modes.add_parser("motion", help="逐帧分析一或两个 R15 候选")
    motion.add_argument("files", nargs="+", type=Path)
    motion.add_argument("--holds", type=Path, help="JSON 数组，声明最终帧上的掌向约束")
    play = modes.add_parser("play", help="复核 Studio 录像目录中的输入、回调和关键画面")
    play.add_argument("source", type=Path)
    bodies = modes.add_parser("bodies", help="在指定测试场景逐帧定位，三体型并排回放")
    bodies.add_argument("source", type=Path)
    bodies.add_argument("--studio-name", help="已打开的 animgen_test 空场景副本名称")
    bodies.add_argument("--frame", required=True, type=int)
    bodies.add_argument("--radius", default=3, type=int)
    fix = modes.add_parser("fix", help="仅对孤立的手腕折返生成建议版本")
    fix.add_argument("source", type=Path)
    fix.add_argument("--holds", type=Path, help="额外保护的最终掌向区间 JSON")
    fix.add_argument("--spec", type=Path, help="原动作规格，提供关键帧、接触等保护条件")
    contact = modes.add_parser("contact", help="诊断地面接触，尝试局部修正并复核整片")
    contact.add_argument("source", type=Path)
    contact.add_argument("--spec", type=Path, help="动作规格，提供姿态与接触保护条件")
    contact.add_argument("--wrist", action="store_true", help="同时修复一处手腕折返，两步均成功才保留")
    contact.add_argument("--studio-name", help="追加三体型实测，最深帧及前后各三帧通过才导出")
    contact.add_argument("--all-edits", action="store_true", help="实测覆盖所有抬升帧和两侧邻帧")
    contact.add_argument("--retry", action="store_true", help="按实测反馈回调一次，并扩大窗口复测")
    ground = modes.add_parser("ground-check", help="在指定测试副本实测三种体型的脚底位置")
    ground.add_argument("source", type=Path)
    ground.add_argument("fixed", type=Path)
    ground.add_argument("--studio-name", required=True)
    ground.add_argument("--frame", required=True, type=int)
    ground.add_argument("--radius", default=3, type=int)
    for mode in (motion, play, bodies, fix, contact, ground):
        mode.add_argument("--out", required=True, type=Path, help="新的或空的评审目录")
    mesh = sub.add_parser("mesh", help="用 Blender 生成具名部件或长杖，回读 GLB")
    mesh.add_argument("spec", type=Path, nargs="?")
    mesh.add_argument("--out", type=Path)
    mesh.add_argument("--style", help="指定长杖配色")
    mesh.add_argument("--patch", type=Path, help="只修改一个具名部件的几何参数")
    mesh.add_argument("--no-render", action="store_true")
    trial = sub.add_parser("trial", help="生成本地战斗试玩场景")
    trial.add_argument("--out", type=Path)
    trial.add_argument("--style", default="eclipse", help="使用 library/props/emberfall_styles.json 中的配色")
    g = sub.add_parser("geode", help="生成晶石台交互原型")
    g.add_argument("prop", type=Path, nargs="?")
    g.add_argument("--hand", choices=["Right", "Left"], default="Right", help="触发晶石台的手")
    g.add_argument("--studio", action="store_true", help="在指定的测试副本检查装配并拍照")
    p = sub.add_parser("preview", help="出候选并在 Studio 截帧")
    p.add_argument("spec", nargs="+", help="可以给多个 spec，依次跑（批量）")
    p.add_argument("--seed", type=int, default=0, help="换一批候选时加 1")
    p.add_argument("-q", "--quiet", action="store_true")
    p.add_argument("--side", action="store_true", help="补拍固定侧面视角，含手速峰和姿态极值")
    p.add_argument("--sampling", choices=["uniform", "events"], help="均匀取样或按最终 R15 事件取样")
    p.add_argument("--autofix", action="store_true", help="硬指标不过的候选按错误标签表自动局部修复（最多 3 轮）")
    r = sub.add_parser("rank", help="读 reviews.json 出排序")
    r.add_argument("clip")
    r.add_argument("--reviews")
    r.add_argument("--reviewer", default="", help="谁排的，比如 claude-code / codex / antigravity")
    k = sub.add_parser("pick", help="记录人挑的结果")
    k.add_argument("clip")
    k.add_argument("candidate")
    k.add_argument("--note", default="")

    rp = sub.add_parser("repair", help="局部修复：只重生成候选的一段帧")
    rp.add_argument("clip")
    rp.add_argument("candidate")
    rp.add_argument("--frames", type=int, nargs=2, required=True, metavar=("START", "END"))
    rp.add_argument("--prompt", help="修复段换一种说法（英文）；修出明显不同的动作通常需要换说法、段长约 50 帧以上")

    ed = sub.add_parser("edit", help="局部手部到位或锁脚，保留段外姿势")
    ed.add_argument("clip")
    ed.add_argument("candidate")
    ed.add_argument("--op", choices=["reach", "plant"], required=True)
    ed.add_argument("--joint", choices=["LeftHand", "RightHand", "LeftFoot", "RightFoot"], required=True)
    ed.add_argument("--window", type=int, nargs=2, required=True, metavar=("LO","HI"), help="两端保持原样")
    ed.add_argument("--hold", type=int, nargs=2, required=True, metavar=("A","B"), help="到位帧段，两端包含")
    position = ed.add_mutually_exclusive_group()
    position.add_argument("--offset", type=float, nargs=3, metavar=("X","Y","Z"), help="相对各体型保持首帧手中心的 HRP 偏移")
    position.add_argument("--target", type=float, nargs=3, metavar=("X","Y","Z"), help="手中心在 HRP 局部坐标系的目标，stud")
    ed.add_argument("--studio", action="store_true", help="读取测试副本各体型的实际关节位置")
    af = sub.add_parser("autofix", help="按评审和硬指标的错误标签自动修复，最多 3 轮，不过就淘汰")
    af.add_argument("clip", nargs="+")
    af.add_argument("--include-warn", action="store_true", help="硬指标的 warn 也当标签")
    af.add_argument("--max-rounds", type=int)

    va = sub.add_parser("vfx-auto", help="找节拍、选配方，写特效计划草稿（不需要 Studio）")
    va.add_argument("clip", nargs="+")
    va.add_argument("--force", action="store_true", help="覆盖已定稿（不是 vfx-auto 写的）计划")
    v = sub.add_parser("vfx", help="挂特效截帧、查 marker 同步、导出")
    v.add_argument("clip")
    v.add_argument("--element", action="append", help="预览哪些元素，可重复；默认 fire 和 water")
    v.add_argument("--body", action="append", help="预览哪些体型，可重复；默认 Masculine 和 Block")
    v.add_argument("--playtest", action="store_true", help="在 playtest 里检查程序化修饰（会启动并停止 playtest）")
    v.add_argument("--ground", choices=["flat", "step"], default="flat",
                   help="playtest 检查用的地面：step 在右脚下垫 0.4 stud 台阶，查地面不平时的贴地")
    v.add_argument("-q", "--quiet", action="store_true")

    w = sub.add_parser("viewer", help="把候选装进测试 place，playtest 里按键切换着看")
    w.add_argument("clip")

    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    if a.cmd == "check":
        res = steps.check(cfg)
        for ok, msg in res:
            print(("✓ " if ok else "✗ ") + msg)
        return 0 if all(ok for ok, _ in res) else 1
    if a.cmd == "context":
        _print(steps.context(cfg, a.request))
    elif a.cmd == "bench":
        try:
            result, ok = benchmark.execute(a, cfg)
        except (OSError, ValueError, RuntimeError) as exc:
            ap.error(str(exc))
        _print(result)
        return 0 if ok else 1
    elif a.cmd == "dynamic":
        from animgen.dynamic_review import review_motion
        from animgen.play_review import review_play

        try:
            if a.mode == "contact":
                from animgen.contact_review import run
                result = run(cfg, a.source, a.out, a.spec, a.wrist, a.studio_name, a.retry, a.all_edits)
                _print(result)
                return 0 if result["accepted"] else 1
            elif a.mode == "ground-check":
                from animgen.ground_studio import compare_studio
                result = compare_studio(cfg.studio, a.studio_name, a.source, a.fixed, a.out, a.frame, a.radius)
                _print(result)
                return 0 if result["verdict"]["accepted"] else 1
            elif a.mode == "bodies":
                from animgen.body_review import capture_window
                _print(capture_window(cfg.studio, a.studio_name, a.source, a.out, a.frame, a.radius))
            elif a.mode == "fix":
                from animgen.dynamic_fix import repair_motion
                holds = json.loads(a.holds.read_text(encoding="utf-8")) if a.holds else []
                result = repair_motion(a.source, a.out, holds, a.spec, cfg=cfg)
                _print(result)
                return 0 if result["accepted"] else 1
            elif a.mode == "motion":
                holds = json.loads(a.holds.read_text(encoding="utf-8")) if a.holds else []
                _print(review_motion(a.files, a.out, holds))
            else:
                _print(review_play(a.source, a.out))
        except (OSError, ValueError, RuntimeError) as exc:
            ap.error(str(exc))
    elif a.cmd == "mesh":
        from animgen.mesh import build, EXAMPLE

        try:
            _print(build(cfg, a.spec or EXAMPLE, a.out, a.style, not a.no_render, a.patch))
        except (OSError, ValueError, RuntimeError) as exc:
            ap.error(str(exc))
    elif a.cmd == "trial":
        from animgen.trial import build

        try:
            _print(build(a.out or cfg.resolve("out_dir") / "emberfall", a.style))
        except (OSError, ValueError) as exc:
            ap.error(str(exc))
    elif a.cmd == "geode":
        from animgen import geode
        try:
            _print(geode.export(cfg, a.prop or geode.EXAMPLE, a.studio, a.hand))
        except (OSError, ValueError) as exc:
            ap.error(str(exc))
    elif a.cmd == "preview":
        if a.side:
            cfg.pipeline["side"] = True
        if a.sampling:
            cfg.pipeline["sampling"] = a.sampling
        res = [steps.preview(cfg, Path(sp), seed=a.seed, verbose=not a.quiet, autofix=a.autofix) for sp in a.spec]
        _print(res[0] if len(res) == 1 else res)
    elif a.cmd == "rank":
        res = steps.rank(cfg, a.clip, Path(a.reviews) if a.reviews else None, a.reviewer)
        _print({"clip": res["clip"], "review_page": str(cfg.resolve("out_dir") / a.clip / "review.md"),
                "ranking": [(x["candidate_id"], x["score"]) for x in res["ranking"]]})
    elif a.cmd == "pick":
        _print(steps.pick(cfg, a.clip, a.candidate, a.note))
    elif a.cmd == "edit":
        from animgen import edits
        from animgen.tools.local_edit import Edit
        try:
            request = Edit(a.op, a.joint, tuple(a.window), tuple(a.hold),
                           tuple(a.target) if a.target else None, tuple(a.offset) if a.offset else None)
            result = edits.run(cfg, a.clip, a.candidate, request, a.studio)
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        _print(result)
        return 0 if result["accepted"] else 1
    elif a.cmd == "repair":
        _print(steps.repair(cfg, a.clip, a.candidate, a.frames, a.prompt))
    elif a.cmd == "auto":
        from animgen import auto
        if a.action == "start":
            if not a.items:
                ap.error("auto start 要给 spec 文件")
            _print(auto.start(cfg, [Path(s) for s in a.items], a.seed))
        elif a.action == "next":
            if not a.items:
                ap.error("auto next 要给 clip 名")
            _print(auto.advance(cfg, a.items))
        else:
            _print(auto.status(cfg, a.items or None))
    elif a.cmd == "worker":
        from animgen import jobqueue
        jobqueue.worker(cfg, poll_s=a.poll, once=a.once)
    elif a.cmd == "autofix":
        res = [steps.autofix(cfg, c, a.include_warn, a.max_rounds) for c in a.clip]
        _print(res[0] if len(res) == 1 else res)
    elif a.cmd == "vfx-auto":
        from animgen.vfx_auto import vfx_auto

        _print([vfx_auto(cfg.resolve("out_dir"), cfg.resolve("library_dir"), c, force=a.force) for c in a.clip])
    elif a.cmd == "vfx":
        _print(steps.vfx(cfg, a.clip, a.element, a.body, a.playtest, verbose=not a.quiet, ground=a.ground))
    elif a.cmd == "viewer":
        _print(steps.viewer(cfg, a.clip))
    return 0


if __name__ == "__main__":
    sys.exit(main())
